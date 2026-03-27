import logging
import os
import json
from datetime import datetime, timezone
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

class LeadGenerationScheduler:
    def __init__(self):
        self.scheduler = BackgroundScheduler()
        self.is_running = False
        self.scheduled_jobs = {}
        self.runs_log = []
        self._load_runs_log()

    def _load_runs_log(self):
        """Load historical runs from file"""
        try:
            if os.path.exists('scheduler_runs.json'):
                with open('scheduler_runs.json', 'r') as f:
                    self.runs_log = json.load(f)
        except Exception as e:
            logger.warning(f"Could not load runs log: {e}")
            self.runs_log = []

    def _save_runs_log(self):
        """Save runs log to file"""
        try:
            with open('scheduler_runs.json', 'w') as f:
                json.dump(self.runs_log, f, indent=2)
        except Exception as e:
            logger.warning(f"Could not save runs log: {e}")

    def add_scheduled_job(self, 
                         job_id: str,
                         description: str,
                         business_url: str,
                         business_description: str,
                         schedule_cron: str = "0 9 * * MON",
                         max_leads: Optional[int] = None):
        """
        Schedule a lead generation job.
        
        Args:
            job_id: Unique identifier for the job
            description: Job description
            business_url: URL of your business
            business_description: Description of your business
            schedule_cron: Cron expression (default: Monday 9 AM)
            max_leads: Maximum leads to process
        """
        try:
            if job_id in self.scheduled_jobs:
                logger.warning(f"Job {job_id} already exists. Removing old job.")
                self.remove_scheduled_job(job_id)

            from main_cli import run_lead_generation

            def job_wrapper():
                logger.info(f"[SCHEDULER] Starting scheduled job: {job_id}")
                try:
                    run_lead_generation(
                        description=business_description,
                        url=business_url,
                        max_leads=max_leads
                    )
                    run_record = {
                        'job_id': job_id,
                        'timestamp': datetime.now(timezone.utc).isoformat(),
                        'status': 'completed',
                        'description': description
                    }
                    logger.info(f"[SCHEDULER] Job {job_id} completed successfully")
                except Exception as e:
                    run_record = {
                        'job_id': job_id,
                        'timestamp': datetime.now(timezone.utc).isoformat(),
                        'status': 'failed',
                        'error': str(e),
                        'description': description
                    }
                    logger.error(f"[SCHEDULER] Job {job_id} failed: {e}")
                
                self.runs_log.append(run_record)
                self._save_runs_log()

            job = self.scheduler.add_job(
                job_wrapper,
                CronTrigger.from_crontab(schedule_cron),
                id=job_id,
                name=description,
                replace_existing=True
            )

            self.scheduled_jobs[job_id] = {
                'id': job_id,
                'description': description,
                'business_url': business_url,
                'business_description': business_description,
                'schedule': schedule_cron,
                'max_leads': max_leads,
                'created_at': datetime.now(timezone.utc).isoformat(),
                'next_run_time': str(job.next_run_time) if job.next_run_time else None
            }

            logger.info(f"Scheduled job '{job_id}' with cron: {schedule_cron}")
            return True

        except Exception as e:
            logger.error(f"Error scheduling job {job_id}: {e}")
            return False

    def remove_scheduled_job(self, job_id: str) -> bool:
        """Remove a scheduled job"""
        try:
            if job_id in self.scheduled_jobs:
                self.scheduler.remove_job(job_id)
                del self.scheduled_jobs[job_id]
                logger.info(f"Removed scheduled job: {job_id}")
                return True
            else:
                logger.warning(f"Job {job_id} not found")
                return False
        except Exception as e:
            logger.error(f"Error removing job {job_id}: {e}")
            return False

    def start(self):
        """Start the scheduler"""
        try:
            if not self.is_running:
                self.scheduler.start()
                self.is_running = True
                logger.info("Scheduler started")
                return True
        except Exception as e:
            logger.error(f"Error starting scheduler: {e}")
            return False

    def stop(self):
        """Stop the scheduler"""
        try:
            if self.is_running:
                self.scheduler.shutdown(wait=False)
                self.is_running = False
                logger.info("Scheduler stopped")
                return True
        except Exception as e:
            logger.error(f"Error stopping scheduler: {e}")
            return False

    def get_status(self) -> Dict[str, Any]:
        """Get scheduler status"""
        return {
            'running': self.is_running,
            'jobs': list(self.scheduled_jobs.values()),
            'total_jobs': len(self.scheduled_jobs),
            'runs_history': self.runs_log[-10:] if self.runs_log else []
        }

    def get_job_status(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get status of a specific job"""
        return self.scheduled_jobs.get(job_id)

    def list_jobs(self):
        """List all scheduled jobs"""
        return list(self.scheduled_jobs.values())

    def update_next_run_times(self):
        """Update next run times for all jobs"""
        for job in self.scheduler.get_jobs():
            if job.id in self.scheduled_jobs:
                self.scheduled_jobs[job.id]['next_run_time'] = str(job.next_run_time) if job.next_run_time else None


scheduler_instance = LeadGenerationScheduler()
