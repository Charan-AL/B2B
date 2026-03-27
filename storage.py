import gspread
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
import logging
import os
from typing import List, Optional
from analytics_engine import analytics_engine

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

SCOPES = [
    'https://www.googleapis.com/auth/spreadsheets',
    'https://www.googleapis.com/auth/drive'
]


def get_google_credentials():
    """
    Get Google API credentials from service account JSON.
    
    Returns:
        Credentials object for Google APIs
    """
    try:
        credentials_path = os.getenv('GOOGLE_CREDENTIALS_PATH', 'credentials.json')
        
        if not os.path.exists(credentials_path):
            logger.error(f"Credentials file not found at {credentials_path}")
            return None
        
        credentials = Credentials.from_service_account_file(
            credentials_path,
            scopes=SCOPES
        )
        
        return credentials
        
    except Exception as e:
        logger.error(f"Error loading Google credentials: {e}")
        return None


def append_to_sheet(row_data: List) -> bool:
    """
    Append a new row to Google Sheets.
    
    Args:
        row_data: List of values [client_name, client_url, email_draft, drive_link]
        
    Returns:
        True if successful, False otherwise
    """
    try:
        credentials = get_google_credentials()
        if not credentials:
            logger.error("Failed to authenticate with Google")
            return False
        
        gc = gspread.authorize(credentials)
        
        spreadsheet_id = os.getenv('GOOGLE_SHEET_ID')
        if not spreadsheet_id:
            logger.error("GOOGLE_SHEET_ID environment variable not set")
            return False
        
        worksheet_name = os.getenv('GOOGLE_SHEET_NAME', 'Leads')
        
        try:
            sh = gc.open_by_key(spreadsheet_id)
            ws = sh.worksheet(worksheet_name)
        except gspread.exceptions.WorksheetNotFound:
            logger.info(f"Worksheet '{worksheet_name}' not found. Creating new one...")
            sh = gc.open_by_key(spreadsheet_id)
            ws = sh.add_worksheet(title=worksheet_name, rows=1000, cols=4)
            
            header_row = ['Client Name', 'Client URL', 'Email Draft', 'PDF Drive Link']
            ws.append_row(header_row)
        
        logger.info(f"Appending row to sheet: {row_data[0] if row_data else 'empty'}")
        ws.append_row(row_data)
        
        logger.info("Row appended successfully to Google Sheets")
        return True
        
    except Exception as e:
        logger.error(f"Error appending to sheet: {e}")
        return False


def upload_pdf(pdf_filepath: str) -> Optional[str]:
    """
    Upload a PDF file to Google Drive and return the shareable link.

    Args:
        pdf_filepath: Path to the PDF file to upload

    Returns:
        Shareable Google Drive link, or None if upload fails
    """
    try:
        if not os.path.exists(pdf_filepath):
            logger.error(f"PDF file not found: {pdf_filepath}")
            return None

        credentials = get_google_credentials()
        if not credentials:
            logger.warning("Failed to authenticate with Google. PDF upload skipped.")
            return None

        try:
            drive_service = build('drive', 'v3', credentials=credentials)

            folder_id = os.getenv('GOOGLE_DRIVE_FOLDER_ID')
            if not folder_id:
                logger.warning("GOOGLE_DRIVE_FOLDER_ID not set. PDF upload skipped.")
                return None

            file_name = os.path.basename(pdf_filepath)
            logger.info(f"Uploading PDF to Google Drive: {file_name}")

            file_metadata = {
                'name': file_name,
                'parents': [folder_id]
            }

            media = MediaFileUpload(pdf_filepath, mimetype='application/pdf')

            file = drive_service.files().create(
                body=file_metadata,
                media_body=media,
                fields='id, webViewLink'
            ).execute()

            file_id = file.get('id')
            logger.info(f"File uploaded successfully. File ID: {file_id}")

            drive_service.permissions().create(
                fileId=file_id,
                body={'type': 'anyone', 'role': 'reader'}
            ).execute()

            shareable_link = file.get('webViewLink')
            logger.info(f"Shareable link generated: {shareable_link}")

            return shareable_link

        except Exception as e:
            if '403' in str(e) and 'storageQuotaExceeded' in str(e):
                logger.warning("Service account storage quota exceeded. Use shared drive or OAuth instead.")
                return None
            raise

    except Exception as e:
        logger.warning(f"PDF upload to Google Drive not available: {e}")
        return None


def check_duplicate_url(client_url: str) -> bool:
    """
    Check if a URL already exists in Google Sheets.

    Args:
        client_url: Website URL to check

    Returns:
        True if URL already exists (duplicate), False otherwise
    """
    try:
        credentials = get_google_credentials()
        if not credentials:
            logger.warning("Failed to authenticate. Skipping duplicate check.")
            return False

        gc = gspread.authorize(credentials)

        spreadsheet_id = os.getenv('GOOGLE_SHEET_ID')
        if not spreadsheet_id:
            logger.warning("GOOGLE_SHEET_ID not set. Skipping duplicate check.")
            return False

        worksheet_name = os.getenv('GOOGLE_SHEET_NAME', 'Leads')

        try:
            sh = gc.open_by_key(spreadsheet_id)
            ws = sh.worksheet(worksheet_name)
        except gspread.exceptions.WorksheetNotFound:
            logger.info(f"Worksheet '{worksheet_name}' not found. This is first run.")
            return False

        try:
            all_rows = ws.get_all_values()
            if not all_rows:
                return False

            for row in all_rows[1:]:
                if len(row) >= 2 and row[1] == client_url:
                    logger.info(f"Duplicate detected: {client_url} already processed")
                    return True

            return False
        except Exception as e:
            logger.warning(f"Error checking for duplicates: {e}")
            return False

    except Exception as e:
        logger.warning(f"Duplicate check failed: {e}")
        return False


def get_analytics_summary() -> dict:
    """
    Get analytics summary from Google Sheets.

    Returns:
        Dictionary with analytics data
    """
    try:
        credentials = get_google_credentials()
        if not credentials:
            return {'error': 'Failed to authenticate'}

        gc = gspread.authorize(credentials)

        spreadsheet_id = os.getenv('GOOGLE_SHEET_ID')
        if not spreadsheet_id:
            return {'error': 'GOOGLE_SHEET_ID not set'}

        sh = gc.open_by_key(spreadsheet_id)
        ws = sh.worksheet(os.getenv('GOOGLE_SHEET_NAME', 'Leads'))

        all_rows = ws.get_all_values()
        if not all_rows:
            return {'total_leads': 0, 'industries': {}, 'by_date': {}}

        total_leads = len(all_rows) - 1
        industries = {}

        for row in all_rows[1:]:
            if len(row) >= 2:
                try:
                    industry = row[2] if len(row) > 2 else 'Unknown'
                    industries[industry] = industries.get(industry, 0) + 1
                except:
                    pass

        return {
            'total_leads': total_leads,
            'industries': industries,
            'leads_by_industry': industries,
            'timestamp': os.popen('date').read().strip()
        }
    except Exception as e:
        logger.warning(f"Error getting analytics: {e}")
        return {'error': str(e), 'total_leads': 0}


def save_lead(client_name: str, client_url: str, email_draft: str, pdf_filepath: str,
              industry: str = "Unknown") -> bool:
    """
    Save a complete lead record (email to sheet + PDF to drive).

    Args:
        client_name: Name of the client
        client_url: Website URL of the client
        email_draft: Generated email content
        pdf_filepath: Path to the generated PDF
        industry: Detected industry

    Returns:
        True if both operations succeed, False otherwise
    """
    try:
        drive_link = upload_pdf(pdf_filepath) if pdf_filepath else ""

        row_data = [
            client_name,
            client_url,
            email_draft,
            drive_link or "Upload failed"
        ]

        success = append_to_sheet(row_data)

        if success:
            # Record in advanced analytics
            analytics_engine.record_lead(
                url=client_url,
                industry=industry,
                email_sent=True,
                pdf_generated=bool(pdf_filepath),
                status="new"
            )

            if pdf_filepath and os.path.exists(pdf_filepath):
                try:
                    os.remove(pdf_filepath)
                    logger.info(f"Cleaned up local PDF: {pdf_filepath}")
                except Exception as e:
                    logger.warning(f"Could not delete local PDF: {e}")

        return success

    except Exception as e:
        logger.error(f"Error saving lead: {e}")
        return False
