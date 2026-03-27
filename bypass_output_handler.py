import os
import json
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from urllib.parse import urlparse

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def generate_bypass_email_template(client_name: str, industry: str,
                                   company_name: str = 'Crew-X',
                                   company_details: str = 'https://www.Crew-X.com') -> str:
    """
    Generate a simple, template-based email with placeholders for bypass mode.

    Args:
        client_name: Client company name
        industry: Client industry
        company_name: Your company name or representative name
        company_details: Your company details/description

    Returns:
        Email body with standard format
    """
    company_info = company_details.strip() if company_details else "(and the details of our website)"

    email_body = f"""Hi {client_name},

I came across your website and was impressed by your work in {industry}.
We specialize in AI-driven marketing automation and can help you streamline
lead generation and outreach to save time and improve conversions.

Would you be open to a quick call this week?

{company_info}

Best regards,
{company_name}
Smart Marketing Assistant Team"""

    return email_body


class BypassOutputHandler:
    """
    Handles saving all bypass mode results to business/output/bypass directory.
    Organizes emails, PDFs, and website details by domain.
    """
    
    def __init__(self, base_dir: str = 'business/output/bypass'):
        """
        Initialize bypass output handler.
        
        Args:
            base_dir: Base directory for bypass outputs (default: business/output/bypass)
        """
        self.base_dir = base_dir
        self.ensure_directories()
    
    def ensure_directories(self) -> None:
        """Create necessary directory structure"""
        try:
            os.makedirs(self.base_dir, exist_ok=True)
            os.makedirs(os.path.join(self.base_dir, 'emails'), exist_ok=True)
            os.makedirs(os.path.join(self.base_dir, 'pdfs'), exist_ok=True)
            os.makedirs(os.path.join(self.base_dir, 'details'), exist_ok=True)
            os.makedirs(os.path.join(self.base_dir, 'metadata'), exist_ok=True)
            logger.info(f"Bypass output directories ensured at {self.base_dir}")
        except Exception as e:
            logger.error(f"Error creating directories: {e}")
    
    def get_safe_filename(self, text: str, max_length: int = 60) -> str:
        """
        Convert text to safe filename.
        
        Args:
            text: Text to convert to filename
            max_length: Maximum length for filename
            
        Returns:
            Safe filename string
        """
        import re
        safe = re.sub(r'[^\w\s-]', '', text).strip()
        safe = re.sub(r'[-\s]+', '_', safe).lower()
        return safe[:max_length] or 'unknown'
    
    def get_domain_from_url(self, url: str) -> str:
        """
        Extract domain from URL.
        
        Args:
            url: Website URL
            
        Returns:
            Domain name without www prefix
        """
        try:
            parsed = urlparse(url)
            domain = parsed.netloc or parsed.path
            domain = domain.replace('www.', '').split(':')[0]
            return domain
        except:
            return 'unknown'
    
    def save_email(self, url: str, email_content: str, client_name: str = '',
                   client_email: str = '', client_industry: str = '') -> Optional[str]:
        """
        Save email content to email.txt file in standard email format.

        Args:
            url: Website URL
            email_content: Email body content
            client_name: Client company name (optional)
            client_email: Client contact email (optional)
            client_industry: Client industry (optional)

        Returns:
            Path to saved email file or None if failed
        """
        try:
            domain = self.get_domain_from_url(url)
            safe_domain = self.get_safe_filename(domain)
            safe_client = self.get_safe_filename(client_name) if client_name else safe_domain

            emails_dir = os.path.join(self.base_dir, 'emails')
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{safe_client}_{timestamp}_email.txt"
            filepath = os.path.join(emails_dir, filename)

            # Generate To and Subject
            email_to = client_email or f"contact@{domain}"
            subject = "AI-driven Marketing Solutions to Boost Your Outreach"

            # Build the email with standard format
            email_lines = []
            email_lines.append(f"To: {email_to}")
            email_lines.append(f"Subject: {subject}")
            email_lines.append("")
            email_lines.append("Body:")
            email_lines.append(email_content)

            with open(filepath, 'w', encoding='utf-8') as f:
                f.write('\n'.join(email_lines))

            logger.info(f"Email saved to {filepath}")
            return filepath
        except Exception as e:
            logger.error(f"Error saving email for {url}: {e}")
            return None
    
    def save_website_details(self, url: str, details: Dict[str, Any], 
                            client_name: str = '') -> Optional[str]:
        """
        Save website details to JSON file.
        
        Args:
            url: Website URL
            details: Dictionary with website details
            client_name: Client company name (optional)
            
        Returns:
            Path to saved details file or None if failed
        """
        try:
            domain = self.get_domain_from_url(url)
            safe_domain = self.get_safe_filename(domain)
            safe_client = self.get_safe_filename(client_name) if client_name else safe_domain
            
            details_dir = os.path.join(self.base_dir, 'details')
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{safe_client}_{timestamp}_details.json"
            filepath = os.path.join(details_dir, filename)
            
            # Prepare details object
            output = {
                'url': url,
                'domain': domain,
                'client_name': client_name or domain,
                'timestamp': datetime.now().isoformat(),
                'details': details
            }
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(output, f, ensure_ascii=False, indent=2)
            
            logger.info(f"Website details saved to {filepath}")
            return filepath
        except Exception as e:
            logger.error(f"Error saving website details for {url}: {e}")
            return None
    
    def save_extracted_emails(self, url: str, emails: List[str], 
                             client_name: str = '') -> Optional[str]:
        """
        Save extracted email addresses to file.
        
        Args:
            url: Website URL
            emails: List of extracted email addresses
            client_name: Client company name (optional)
            
        Returns:
            Path to saved emails file or None if failed
        """
        try:
            if not emails:
                logger.info(f"No emails to save for {url}")
                return None
            
            domain = self.get_domain_from_url(url)
            safe_domain = self.get_safe_filename(domain)
            safe_client = self.get_safe_filename(client_name) if client_name else safe_domain
            
            details_dir = os.path.join(self.base_dir, 'details')
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{safe_client}_{timestamp}_extracted_emails.txt"
            filepath = os.path.join(details_dir, filename)
            
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(f"Extracted Emails from: {url}\n")
                f.write(f"Total Emails Found: {len(emails)}\n")
                f.write(f"Generated: {datetime.now().isoformat()}\n")
                f.write("=" * 80 + "\n\n")
                for email in sorted(set(emails)):
                    f.write(f"{email}\n")
            
            logger.info(f"Extracted emails saved to {filepath}")
            return filepath
        except Exception as e:
            logger.error(f"Error saving extracted emails for {url}: {e}")
            return None
    
    def save_pdf(self, url: str, pdf_source_path: str, 
                client_name: str = '') -> Optional[str]:
        """
        Copy PDF to bypass output directory.
        
        Args:
            url: Website URL
            pdf_source_path: Path to source PDF file
            client_name: Client company name (optional)
            
        Returns:
            Path to saved PDF file or None if failed
        """
        try:
            if not os.path.exists(pdf_source_path):
                logger.warning(f"Source PDF not found: {pdf_source_path}")
                return None
            
            import shutil
            
            domain = self.get_domain_from_url(url)
            safe_domain = self.get_safe_filename(domain)
            safe_client = self.get_safe_filename(client_name) if client_name else safe_domain
            
            pdfs_dir = os.path.join(self.base_dir, 'pdfs')
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{safe_client}_{timestamp}_proposal.pdf"
            dest_path = os.path.join(pdfs_dir, filename)
            
            shutil.copy2(pdf_source_path, dest_path)
            logger.info(f"PDF saved to {dest_path}")
            return dest_path
        except Exception as e:
            logger.error(f"Error saving PDF for {url}: {e}")
            return None
    
    def save_bypass_result(self, url: str, result_data: Dict[str, Any]) -> Dict[str, str]:
        """
        Save complete bypass result including all details.

        Args:
            url: Website URL
            result_data: Dictionary with result data (email, pdf_path, extracted_emails, etc.)

        Returns:
            Dictionary with paths to all saved files
        """
        saved_paths = {
            'email': None,
            'details': None,
            'extracted_emails': None,
            'pdf': None
        }

        try:
            client_name = result_data.get('client_name', '')
            client_industry = result_data.get('client_industry', '')
            extracted_emails = result_data.get('extracted_emails', [])

            # Generate simplified email template for bypass mode
            company_details = result_data.get('company_details', '')
            email_content = generate_bypass_email_template(
                client_name=client_name or 'Valued Client',
                industry=client_industry or 'your industry',
                company_name='Pratham',
                company_details=company_details
            )

            # Save email with To/Subject/Body format
            client_email = extracted_emails[0] if extracted_emails else ''
            saved_paths['email'] = self.save_email(
                url, email_content, client_name,
                client_email=client_email,
                client_industry=client_industry
            )

            # Save extracted emails list
            if extracted_emails:
                saved_paths['extracted_emails'] = self.save_extracted_emails(
                    url, extracted_emails, client_name
                )

            # Save website analysis details
            analysis_data = result_data.get('analysis', {})
            if analysis_data:
                saved_paths['details'] = self.save_website_details(
                    url, analysis_data, client_name
                )

            # Save PDF
            pdf_path = result_data.get('pdf_filepath', '')
            if pdf_path:
                saved_paths['pdf'] = self.save_pdf(url, pdf_path, client_name)

            logger.info(f"Bypass result saved for {url}: {saved_paths}")
            return saved_paths

        except Exception as e:
            logger.error(f"Error saving bypass result for {url}: {e}")
            return saved_paths
    
    def save_bypass_session_summary(self, session_data: Dict[str, Any]) -> Optional[str]:
        """
        Save a summary of the entire bypass session.
        
        Args:
            session_data: Dictionary with session information
            
        Returns:
            Path to saved summary file or None if failed
        """
        try:
            metadata_dir = os.path.join(self.base_dir, 'metadata')
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"bypass_session_{timestamp}_summary.json"
            filepath = os.path.join(metadata_dir, filename)
            
            output = {
                'session_timestamp': datetime.now().isoformat(),
                'total_urls': session_data.get('total_urls', 0),
                'successful': session_data.get('successful', 0),
                'failed': session_data.get('failed', 0),
                'urls_processed': session_data.get('urls_processed', []),
                'industry': session_data.get('industry', ''),
                'my_url': session_data.get('my_url', '')
            }
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(output, f, ensure_ascii=False, indent=2)
            
            logger.info(f"Bypass session summary saved to {filepath}")
            return filepath
        except Exception as e:
            logger.error(f"Error saving bypass session summary: {e}")
            return None


# Global instance
bypass_output_handler = BypassOutputHandler()
