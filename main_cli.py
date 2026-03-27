from dotenv import load_dotenv
load_dotenv()

import os
os.environ['GOOGLE_API_USE_SHEETS_API'] = 'true'

import argparse
import sys
import logging
from typing import Optional, Dict, Any, Callable, List
import warnings
warnings.filterwarnings('ignore', message='.*file_cache is unavailable.*')

import json
from datetime import datetime, timezone, timezone
import shutil
from urllib.parse import urlparse
import subprocess

from analyzer import analyze_website
from lead_finder import find_leads, validate_and_clean_urls
from creator import create_content
from storage import save_lead, check_duplicate_url
from analytics_engine import analytics_engine
from email_extractor import process_client_email

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def validate_arguments(args) -> bool:
    if not args.url:
        logger.error("--url argument is required")
        return False
    if not args.description:
        logger.error("--description argument is required")
        return False
    return True


def extract_business_name(url: str) -> str:
    try:
        parsed = urlparse(url)
        domain = parsed.netloc or parsed.path
        domain = domain.replace('www.', '').split('.')[0]
        return domain.replace('-', ' ').title()
    except:
        return "Our Company"


def extract_client_name(url: str) -> str:
    try:
        parsed = urlparse(url)
        domain = parsed.netloc or parsed.path
        domain = domain.replace('www.', '').split('.')[0]
        return domain.replace('-', ' ').title()
    except:
        return url


def safe_slug(value: str) -> str:
    keep = "abcdefghijklmnopqrstuvwxyz0123456789-_"
    v = value.lower().strip().replace(' ', '-')
    v = ''.join(ch for ch in v if ch in keep)
    return v[:60] or 'item'


def ensure_result_dirs() -> Dict[str, str]:
    base = 'result'
    clients_dir = os.path.join(base, 'clients')
    pdfs_dir = os.path.join(base, 'pdfs')
    os.makedirs(base, exist_ok=True)
    os.makedirs(clients_dir, exist_ok=True)
    os.makedirs(pdfs_dir, exist_ok=True)
    return {'base': base, 'clients': clients_dir, 'pdfs': pdfs_dir}


def write_urls_scanned(urls: List[str], base_dir: str) -> None:
    path = os.path.join(base_dir, 'urls_scanned.txt')
    timestamp = datetime.now(timezone.utc).isoformat()
    try:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(f"# URLs scanned on {timestamp}\n")
            for u in urls:
                f.write(f"{u}\n")
        logger.info(f"Saved URL list to {path}")
    except Exception as e:
        logger.warning(f"Could not write URL list: {e}")


def write_client_record(index: int, client_url: str, data: Dict[str, Any], paths: Dict[str, str]) -> None:
    try:
        parsed = urlparse(client_url)
        domain = parsed.netloc or parsed.path
        domain = domain.replace('www.', '')
        base_name = f"{index:03d}_{safe_slug(domain)}"
        record_path = os.path.join(paths['clients'], f"{base_name}.json")
        with open(record_path, 'w', encoding='utf-8') as jf:
            json.dump(data, jf, ensure_ascii=False, indent=2)
        email_text = data.get('email_draft') or ''
        if email_text:
            email_path = os.path.join(paths['clients'], f"{base_name}_email.txt")
            with open(email_path, 'w', encoding='utf-8') as ef:
                ef.write(email_text)
        logger.info(f"Saved local record for {client_url} -> {record_path}")
    except Exception as e:
        logger.warning(f"Could not write local record for {client_url}: {e}")


def run_lead_generation(description: str, url: str, max_leads: Optional[int] = None, event_sink: Optional[Callable[[Dict[str, Any]], None]] = None, forced_industry: Optional[str] = None) -> None:
    def send(event_type: str, payload: Dict[str, Any]) -> None:
        if event_sink:
            try:
                event_sink({'type': event_type, **payload})
            except Exception:
                pass

    try:
        start_time = datetime.now(timezone.utc)
        logger.info("=" * 60)
        logger.info("Starting Lead Generation Pipeline")
        logger.info("=" * 60)
        result_paths = ensure_result_dirs()

        send('pipeline_start', {'input': {'url': url, 'max_leads': max_leads}})

        logger.info("\nStep 1: Analyzing your website...")
        my_business_data = analyze_website(url, user_description=description)
        send('my_site_analyzed', {'analysis': my_business_data})

        target_industry = (forced_industry or (my_business_data or {}).get("industry", "")).lower()
        if not target_industry or target_industry == "unknown":
            logger.error("Failed to determine industry. Provide --industry to override and continue.")
            write_urls_scanned([], result_paths['base'])
            send('pipeline_aborted', {'reason': 'industry_unknown'})
            return

        my_business_name = extract_business_name(url)
        my_summary = f"{description}\n\nDetails: {(my_business_data or {}).get('summary', description)}"

        logger.info(f"Your Business: {my_business_name}")
        logger.info(f"Industry: {target_industry}")
        logger.info(f"Summary: {my_business_data.get('summary', 'N/A')}")

        logger.info("\nStep 2: Finding leads in the target industry...")
        client_urls = find_leads(target_industry, num_results=15)

        if not client_urls:
            logger.warning("No leads found. Please check your API keys and internet connection.")
            write_urls_scanned([], result_paths['base'])
            send('leads_found', {'urls': []})
            send('pipeline_aborted', {'reason': 'no_leads_found'})
            return

        client_urls = validate_and_clean_urls(client_urls)
        if max_leads:
            client_urls = client_urls[:max_leads]

        write_urls_scanned(client_urls, result_paths['base'])
        send('leads_found', {'urls': client_urls})

        logger.info(f"Found {len(client_urls)} leads to process")
        logger.info("\n" + "=" * 60)
        logger.info(f"Processing {len(client_urls)} leads...")
        logger.info("=" * 60)

        successful_leads = 0
        failed_leads = 0
        duplicates_skipped = 0
        records = {}

        for idx, client_url in enumerate(client_urls, 1):
            logger.info(f"\n[{idx}/{len(client_urls)}] Processing: {client_url}")
            send('lead_start', {'index': idx, 'url': client_url})
            record: Dict[str, Any] = {
                'index': idx,
                'client_url': client_url,
                'status': 'started',
                'timestamp': datetime.now(timezone.utc).isoformat()
            }

            if check_duplicate_url(client_url):
                logger.warning(f"  ✗ Skipping {client_url}: Already processed (duplicate)")
                record['status'] = 'skipped_duplicate'
                records[client_url] = record
                write_client_record(idx, client_url, record, result_paths)
                send('lead_skipped', {'index': idx, 'url': client_url, 'reason': 'duplicate'})
                duplicates_skipped += 1
                continue

            try:
                logger.info("  → Analyzing client website...")
                client_data = analyze_website(client_url)
                record['analysis'] = {
                    'summary': client_data.get('summary', ''),
                    'industry': client_data.get('industry', target_industry),
                    'extracted_text': client_data.get('extracted_text', '')
                }
                send('lead_analyzed', {'index': idx, 'url': client_url, 'analysis': record['analysis']})

                if not client_data or client_data.get("summary") == "Unable to extract sufficient content":
                    logger.warning(f"  ✗ Skipping {client_url}: Could not extract sufficient content")
                    record['status'] = 'skipped_insufficient_content'
                    records[client_url] = record
                    write_client_record(idx, client_url, record, result_paths)
                    send('lead_skipped', {'index': idx, 'url': client_url, 'reason': 'insufficient_content'})
                    failed_leads += 1
                    continue

                client_name = extract_client_name(client_url)
                client_industry = client_data.get("industry", target_industry)
                record['client_name'] = client_name
                record['client_industry'] = client_industry

                logger.info("  → Generating personalized content...")
                content = create_content(
                    my_summary,
                    client_data.get("summary", ""),
                    client_industry,
                    client_name
                )

                email_draft = content.get("email_draft", "")
                pdf_filepath = content.get("pdf_filepath", "")
                record['email_draft'] = email_draft
                record['pdf_filepath_original'] = pdf_filepath
                send('lead_content_generated', {'index': idx, 'url': client_url, 'has_email': bool(email_draft), 'has_pdf': bool(pdf_filepath)})

                if not email_draft:
                    logger.warning(f"  ✗ Skipping {client_url}: Failed to generate email")
                    record['status'] = 'skipped_email_generation_failed'
                    records[client_url] = record
                    write_client_record(idx, client_url, record, result_paths)
                    send('lead_skipped', {'index': idx, 'url': client_url, 'reason': 'email_generation_failed'})
                    failed_leads += 1
                    continue

                copied_pdf_path = ''
                try:
                    if pdf_filepath and os.path.exists(pdf_filepath):
                        parsed = urlparse(client_url)
                        domain = parsed.netloc or parsed.path
                        domain = domain.replace('www.', '')
                        base_name = f"{idx:03d}_{safe_slug(domain)}.pdf"
                        dest_path = os.path.join(result_paths['pdfs'], base_name)
                        shutil.copy2(pdf_filepath, dest_path)
                        copied_pdf_path = dest_path
                        logger.info(f"  → Archived PDF locally at {dest_path}")
                except Exception as e:
                    logger.warning(f"  ⚠ Could not archive PDF locally: {e}")

                record['pdf_filepath_local'] = copied_pdf_path

                logger.info("  → Extracting client email and generating outreach email...")
                email_result = process_client_email(
                    client_name,
                    client_url,
                    client_industry,
                    result_paths['clients']
                )
                record['client_email'] = email_result.get('contact_email')
                record['email_file'] = email_result.get('saved_filepath')

                if email_result.get('contact_email'):
                    logger.info(f"  → Found client email: {email_result['contact_email']}")
                if email_result.get('saved_filepath'):
                    logger.info(f"  → Outreach email saved to: {email_result['saved_filepath']}")

                logger.info("  → Saving to Google Sheets and Drive...")
                success = save_lead(
                    client_name,
                    client_url,
                    email_draft,
                    pdf_filepath,
                    industry=client_industry
                )

                if success:
                    logger.info(f"  ✓ Successfully saved lead: {client_name}")
                    record['status'] = 'success'
                    successful_leads += 1
                    send('lead_saved', {'index': idx, 'url': client_url, 'status': 'success'})
                else:
                    logger.warning(f"  ⚠ Lead saved to sheet but PDF upload may have failed")
                    record['status'] = 'partial_success'
                    successful_leads += 1
                    send('lead_saved', {'index': idx, 'url': client_url, 'status': 'partial_success'})

                records[client_url] = record
                write_client_record(idx, client_url, record, result_paths)

            except Exception as e:
                logger.error(f"  ✗ Error processing {client_url}: {e}")
                record['status'] = 'failed'
                record['error'] = str(e)
                records[client_url] = record
                write_client_record(idx, client_url, record, result_paths)
                send('lead_error', {'index': idx, 'url': client_url, 'error': str(e)})
                failed_leads += 1
                continue

        try:
            summary = {
                'timestamp': datetime.now(timezone.utc).isoformat(),
                'total': len(client_urls),
                'successful': successful_leads,
                'failed': failed_leads
            }
            with open(os.path.join(result_paths['base'], 'summary.json'), 'w', encoding='utf-8') as sf:
                json.dump(summary, sf, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning(f"Could not write run summary: {e}")

        # Record run metrics to advanced analytics
        try:
            run_duration = (datetime.now(timezone.utc) - start_time).total_seconds()
            analytics_engine.record_run(
                run_id=datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S'),
                leads_found=len(client_urls),
                leads_processed=successful_leads,
                duplicates_skipped=duplicates_skipped,
                duration_seconds=run_duration
            )
        except Exception as e:
            logger.warning(f"Could not record run metrics: {e}")

        logger.info("\n" + "=" * 60)
        logger.info("PROCESS COMPLETE")
        logger.info("=" * 60)
        logger.info(f"Successfully processed: {successful_leads} leads")
        logger.info(f"Failed: {failed_leads} leads")
        logger.info("All leads saved to Google Sheets and Drive")
        logger.info("Local results saved under 'result/'")
        logger.info("=" * 60)
        send('pipeline_complete', {'successful': successful_leads, 'failed': failed_leads})

    except KeyboardInterrupt:
        logger.info("\n\nProcess interrupted by user")
        send('pipeline_aborted', {'reason': 'keyboard_interrupt'})
        sys.exit(0)
    except Exception as e:
        logger.error(f"Unexpected error in lead generation pipeline: {e}")
        send('pipeline_aborted', {'reason': 'unexpected_error', 'error': str(e)})
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(
        description="B2B Lead Generation and Content Creation Tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main_cli.py --description "We build accounting software for law firms." --url "https://my-company.com"
  python main_cli.py --description "AI-powered marketing automation" --url "my-startup.com" --max-leads 5
  python main_cli.py schedule --add --id "weekly_run" --description "Weekly lead discovery" --url "https://my-company.com" --business-description "We build software" --cron "0 9 * * MON"
  python main_cli.py schedule --list
  python main_cli.py schedule --start
        """
    )

    subparsers = parser.add_subparsers(dest='command', help='Command to run')

    generate_parser = subparsers.add_parser('generate', help='Generate leads (default)')
    generate_parser.add_argument('--description', type=str, help='Description of your business and services', required=True)
    generate_parser.add_argument('--url', type=str, help='URL of your company website', required=True)
    generate_parser.add_argument('--max-leads', type=int, default=None, help='Maximum number of leads to process')
    generate_parser.add_argument('--industry', type=str, default=None, help='Override target industry')
    generate_parser.add_argument('--visual', action='store_true', help='Open the live dashboard')
    generate_parser.add_argument('--no-visual', action='store_true', help='Run in CLI-only mode')
    generate_parser.add_argument('--ui-port', type=int, default=5000, help='Port for the live dashboard')

    schedule_parser = subparsers.add_parser('schedule', help='Manage scheduled lead generation jobs')
    schedule_parser.add_argument('--add', action='store_true', help='Add a new scheduled job')
    schedule_parser.add_argument('--remove', action='store_true', help='Remove a scheduled job')
    schedule_parser.add_argument('--list', action='store_true', help='List all scheduled jobs')
    schedule_parser.add_argument('--start', action='store_true', help='Start the scheduler')
    schedule_parser.add_argument('--stop', action='store_true', help='Stop the scheduler')
    schedule_parser.add_argument('--status', action='store_true', help='Get scheduler status')
    schedule_parser.add_argument('--id', type=str, help='Job ID')
    schedule_parser.add_argument('--description', type=str, help='Job description')
    schedule_parser.add_argument('--url', type=str, help='Business URL')
    schedule_parser.add_argument('--business-description', type=str, help='Business description')
    schedule_parser.add_argument('--cron', type=str, default='0 9 * * MON', help='Cron schedule (default: Monday 9 AM)')
    schedule_parser.add_argument('--max-leads', type=int, help='Maximum leads per run')

    args = parser.parse_args()

    if args.command == 'schedule':
        _handle_scheduler_command(args)
    elif args.command == 'generate' or args.command is None:
        args_to_use = args if args.command == 'generate' else type('obj', (object,), {
            'description': getattr(args, 'description', None),
            'url': getattr(args, 'url', None),
            'max_leads': getattr(args, 'max_leads', None),
            'industry': getattr(args, 'industry', None),
            'visual': getattr(args, 'visual', False),
            'no_visual': getattr(args, 'no_visual', False),
            'ui_port': getattr(args, 'ui_port', 5000)
        })()

        if not args_to_use.description or not args_to_use.url:
            parser.print_help()
            sys.exit(1)

        if args_to_use.visual or not args_to_use.no_visual:
            cmd = [
                sys.executable,
                'web_app.py',
                '--auto-open',
                '--port', str(args_to_use.ui_port),
                '--url', args_to_use.url,
                '--description', args_to_use.description,
            ]
            if args_to_use.max_leads is not None:
                cmd.extend(['--max-leads', str(args_to_use.max_leads)])
            if args_to_use.industry:
                cmd.extend(['--industry', args_to_use.industry])
            print(f"Launching dashboard at http://localhost:{args_to_use.ui_port} ...")
            raise SystemExit(subprocess.call(cmd))

        run_lead_generation(
            description=args_to_use.description,
            url=args_to_use.url,
            max_leads=args_to_use.max_leads,
            forced_industry=args_to_use.industry
        )


def _handle_scheduler_command(args):
    """Handle scheduler subcommand"""
    from scheduler import scheduler_instance

    if args.list:
        jobs = scheduler_instance.list_jobs()
        if not jobs:
            print("No scheduled jobs found.")
        else:
            print("\nScheduled Jobs:")
            for job in jobs:
                print(f"  ID: {job['id']}")
                print(f"    Description: {job['description']}")
                print(f"    Schedule: {job['schedule']}")
                print(f"    URL: {job['business_url']}")
                print(f"    Next Run: {job.get('next_run_time', 'N/A')}")
                print()

    elif args.add:
        if not all([args.id, args.description, args.url, args.business_description]):
            print("Error: --add requires --id, --description, --url, and --business-description")
            sys.exit(1)

        success = scheduler_instance.add_scheduled_job(
            job_id=args.id,
            description=args.description,
            business_url=args.url,
            business_description=args.business_description,
            schedule_cron=args.cron,
            max_leads=args.max_leads
        )

        if success:
            print(f"✓ Job '{args.id}' scheduled successfully")
            print(f"  Schedule: {args.cron}")
        else:
            print(f"✗ Failed to schedule job '{args.id}'")
            sys.exit(1)

    elif args.remove:
        if not args.id:
            print("Error: --remove requires --id")
            sys.exit(1)

        success = scheduler_instance.remove_scheduled_job(args.id)
        if success:
            print(f"✓ Job '{args.id}' removed")
        else:
            print(f"✗ Failed to remove job '{args.id}'")
            sys.exit(1)

    elif args.start:
        success = scheduler_instance.start()
        if success:
            print("✓ Scheduler started")
        else:
            print("✗ Failed to start scheduler")
            sys.exit(1)

    elif args.stop:
        success = scheduler_instance.stop()
        if success:
            print("✓ Scheduler stopped")
        else:
            print("✗ Failed to stop scheduler")
            sys.exit(1)

    elif args.status:
        status = scheduler_instance.get_status()
        print(f"\nScheduler Status:")
        print(f"  Running: {status['running']}")
        print(f"  Total Jobs: {status['total_jobs']}")
        if status['jobs']:
            print(f"  Jobs:")
            for job in status['jobs']:
                print(f"    - {job['id']}: {job['next_run_time']}")
        if status['runs_history']:
            print(f"  Recent Runs:")
            for run in status['runs_history'][-5:]:
                print(f"    - {run['job_id']}: {run['status']} ({run['timestamp']})")

    else:
        print("Use 'python main_cli.py schedule --help' for usage")


if __name__ == '__main__':
    main()
