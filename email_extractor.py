import requests
import re
import logging
import os
from typing import Optional, List, Dict
from datetime import datetime
from urllib.parse import urlparse

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def extract_emails_from_website(url: str) -> List[str]:
    """
    Extract email addresses from a website using ScraperAPI.
    
    Args:
        url: Website URL to scrape
        
    Returns:
        List of email addresses found
    """
    api_key = os.getenv('SCRAPERAPI_API_KEY')
    
    if not api_key:
        logger.warning("SCRAPERAPI_API_KEY not set in environment")
        return []
    
    try:
        if not url.startswith('http'):
            url = 'https://' + url
        
        logger.info(f"Scraping {url} for email addresses using ScraperAPI")
        
        payload = {
            'api_key': api_key,
            'url': url
        }
        
        response = requests.get('https://api.scraperapi.com/', params=payload, timeout=30)
        response.raise_for_status()
        
        html_content = response.text
        
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        emails = list(set(re.findall(email_pattern, html_content)))
        
        if emails:
            logger.info(f"Found {len(emails)} email(s) on {url}: {emails[:3]}")
        else:
            logger.warning(f"No emails found on {url}")
        
        return emails
        
    except requests.exceptions.RequestException as e:
        logger.error(f"Error scraping {url}: {e}")
        return []
    except Exception as e:
        logger.error(f"Error extracting emails from {url}: {e}")
        return []


def get_contact_email(emails: List[str], domain: str) -> Optional[str]:
    """
    Get the most relevant contact email from a list.
    Prioritizes common contact addresses like contact@, info@, hello@, etc.
    
    Args:
        emails: List of email addresses
        domain: Domain of the website (for filtering)
        
    Returns:
        Most relevant email or None
    """
    if not emails:
        return None
    
    contact_keywords = ['contact', 'info', 'hello', 'support', 'business', 'sales', 'inquiry']
    
    for keyword in contact_keywords:
        for email in emails:
            if keyword.lower() in email.lower():
                return email
    
    for email in emails:
        if domain.lower() in email.lower():
            return email
    
    return emails[0] if emails else None


def generate_email_content(client_name: str, client_url: str, client_industry: str, 
                           client_email: Optional[str] = None) -> Dict[str, str]:
    """
    Generate a formatted outreach email with company details from .env.
    
    Args:
        client_name: Name of the client company
        client_url: Website URL of the client
        client_industry: Industry of the client
        client_email: Email address to send to
        
    Returns:
        Dictionary with 'to', 'subject', 'body', and 'full_email' keys
    """
    company_name = os.getenv('COMPANY_NAME', 'Our Company')
    company_email = os.getenv('COMPANY_EMAIL', 'contact@company.com')
    company_website = os.getenv('COMPANY_WEBSITE', 'https://www.company.com')
    company_phone = os.getenv('COMPANY_PHONE', '')
    company_address = os.getenv('COMPANY_ADDRESS', '')
    
    email_to = client_email or f"contact@{urlparse(client_url).netloc.replace('www.', '')}"
    
    subject = f"AI-driven Marketing Solutions to Boost Your Outreach"
    
    body = f"""Hi {client_name},

I came across your website and was impressed by your work in {client_industry}. 

We specialize in AI-driven marketing automation and can help you streamline lead generation and outreach to save time and improve conversions.

Would you be open to a quick call this week?

About {company_name}:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Website: {company_website}
Email: {company_email}"""
    
    if company_phone:
        body += f"\nPhone: {company_phone}"
    
    if company_address:
        body += f"\nAddress: {company_address}"
    
    body += f"""

Best regards,
{company_name}
Smart Marketing Assistant Team"""
    
    full_email = f"""To: {email_to}
Subject: {subject}

{body}"""
    
    return {
        'to': email_to,
        'subject': subject,
        'body': body,
        'full_email': full_email
    }


def save_email_to_file(client_name: str, email_content: Dict[str, str], 
                       base_dir: str = 'result/clients') -> Optional[str]:
    """
    Save formatted email to a .txt file in the clients directory.
    
    Args:
        client_name: Name of the client (for filename)
        email_content: Dictionary with email content from generate_email_content()
        base_dir: Base directory for saving emails
        
    Returns:
        Path to saved file or None if failed
    """
    try:
        os.makedirs(base_dir, exist_ok=True)
        
        safe_filename = re.sub(r'[^\w\s-]', '', client_name).strip()
        safe_filename = re.sub(r'[-\s]+', '_', safe_filename)[:60]
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"{safe_filename}_{timestamp}_email.txt"
        filepath = os.path.join(base_dir, filename)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(email_content['full_email'])
        
        logger.info(f"Email saved to {filepath}")
        return filepath
        
    except Exception as e:
        logger.error(f"Error saving email to file: {e}")
        return None


def process_client_email(client_name: str, client_url: str, client_industry: str,
                        base_dir: str = 'result/clients') -> Dict[str, any]:
    """
    Complete workflow: Extract email from website, generate email content, and save to file.
    
    Args:
        client_name: Name of the client company
        client_url: Website URL of the client
        client_industry: Industry of the client
        base_dir: Directory to save emails
        
    Returns:
        Dictionary with extraction results and file path
    """
    result = {
        'client_name': client_name,
        'client_url': client_url,
        'client_industry': client_industry,
        'extracted_emails': [],
        'contact_email': None,
        'email_content': None,
        'saved_filepath': None,
        'success': False
    }
    
    try:
        extracted_emails = extract_emails_from_website(client_url)
        result['extracted_emails'] = extracted_emails
        
        domain = urlparse(client_url).netloc.replace('www.', '')
        contact_email = get_contact_email(extracted_emails, domain)
        result['contact_email'] = contact_email
        
        email_content = generate_email_content(client_name, client_url, client_industry, contact_email)
        result['email_content'] = email_content
        
        saved_path = save_email_to_file(client_name, email_content, base_dir)
        result['saved_filepath'] = saved_path
        
        if saved_path:
            result['success'] = True
            logger.info(f"Email processing completed for {client_name}")
        
    except Exception as e:
        logger.error(f"Error processing email for {client_name}: {e}")
    
    return result
