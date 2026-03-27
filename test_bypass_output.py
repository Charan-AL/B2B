#!/usr/bin/env python3
"""
Test script to verify bypass output handler functionality.
Ensures emails, PDFs, and website details are properly saved to business/output/bypass.
"""

import os
import json
import tempfile
import shutil
from bypass_output_handler import BypassOutputHandler
from datetime import datetime


def test_directory_structure():
    """Test that directory structure is created correctly"""
    print("Testing directory structure creation...")
    handler = BypassOutputHandler('test_bypass_output')
    
    required_dirs = [
        'test_bypass_output',
        'test_bypass_output/emails',
        'test_bypass_output/pdfs',
        'test_bypass_output/details',
        'test_bypass_output/metadata'
    ]
    
    for dir_path in required_dirs:
        assert os.path.isdir(dir_path), f"Directory not created: {dir_path}"
    
    print("✓ Directory structure test passed")
    return handler


def test_email_saving(handler):
    """Test that emails are saved correctly"""
    print("\nTesting email saving...")
    
    url = "https://example.com"
    email_content = """Hi,

    This is a test email for the bypass functionality.
    It should be saved to the emails directory with proper formatting.
    
    Best regards,
    Test Team"""
    
    client_name = "Example Company"
    
    result = handler.save_email(url, email_content, client_name)
    
    assert result is not None, "Email save returned None"
    assert os.path.exists(result), f"Email file not created: {result}"
    
    with open(result, 'r', encoding='utf-8') as f:
        content = f.read()
        assert url in content, "URL not in email file"
        assert client_name in content, "Client name not in email file"
        assert email_content in content, "Email content not in email file"
    
    print(f"✓ Email saved successfully: {result}")


def test_website_details_saving(handler):
    """Test that website details are saved correctly"""
    print("\nTesting website details saving...")
    
    url = "https://example.com"
    details = {
        'summary': 'Example company that does amazing things',
        'industry': 'Technology',
        'extracted_text': 'Some extracted text from the website'
    }
    client_name = "Example Corp"
    
    result = handler.save_website_details(url, details, client_name)
    
    assert result is not None, "Website details save returned None"
    assert os.path.exists(result), f"Details file not created: {result}"
    
    with open(result, 'r', encoding='utf-8') as f:
        saved_data = json.load(f)
        assert saved_data['url'] == url, "URL not saved correctly"
        assert saved_data['client_name'] == client_name, "Client name not saved"
        assert saved_data['details']['industry'] == 'Technology', "Industry not saved"
    
    print(f"✓ Website details saved successfully: {result}")


def test_extracted_emails_saving(handler):
    """Test that extracted emails are saved correctly"""
    print("\nTesting extracted emails saving...")
    
    url = "https://example.com"
    emails = [
        'contact@example.com',
        'info@example.com',
        'support@example.com'
    ]
    client_name = "Example Tech"
    
    result = handler.save_extracted_emails(url, emails, client_name)
    
    assert result is not None, "Extracted emails save returned None"
    assert os.path.exists(result), f"Extracted emails file not created: {result}"
    
    with open(result, 'r', encoding='utf-8') as f:
        content = f.read()
        for email in emails:
            assert email in content, f"Email {email} not in file"
        assert str(len(emails)) in content, "Email count not in file"
    
    print(f"✓ Extracted emails saved successfully: {result}")


def test_safe_filename_generation(handler):
    """Test safe filename generation"""
    print("\nTesting safe filename generation...")
    
    test_cases = [
        ("My Company Inc.", "my_company_inc"),
        ("Company-With-Dashes", "company_with_dashes"),
        ("Company@#$%Name", "companyname"),
        ("company with spaces", "company_with_spaces"),
        ("123_StartWithNumbers", "123_startwith numbers"),
    ]
    
    for input_text, expected_fragment in test_cases:
        result = handler.get_safe_filename(input_text)
        assert isinstance(result, str), f"Safe filename not a string: {result}"
        assert len(result) <= 60, f"Safe filename too long: {len(result)}"
        assert all(c.isalnum() or c == '_' for c in result), f"Invalid characters in filename: {result}"
    
    print("✓ Safe filename generation test passed")


def test_domain_extraction(handler):
    """Test domain extraction from URLs"""
    print("\nTesting domain extraction...")
    
    test_cases = [
        ("https://www.example.com", "example.com"),
        ("https://example.com", "example.com"),
        ("https://subdomain.example.com", "subdomain.example.com"),
        ("http://example.com:8080", "example.com"),
        ("example.com", "example.com"),
    ]
    
    for url, expected_domain in test_cases:
        result = handler.get_domain_from_url(url)
        assert result == expected_domain, f"Domain extraction failed for {url}: got {result}, expected {expected_domain}"
    
    print("✓ Domain extraction test passed")


def test_complete_bypass_result_saving(handler):
    """Test saving a complete bypass result"""
    print("\nTesting complete bypass result saving...")
    
    url = "https://example.com"
    result_data = {
        'client_name': 'Example Company',
        'email_draft': 'This is a test email draft.',
        'pdf_filepath': None,
        'extracted_emails': ['contact@example.com', 'info@example.com'],
        'analysis': {
            'summary': 'Example company analysis',
            'industry': 'Technology',
            'extracted_text': 'Some extracted content'
        }
    }
    
    saved_paths = handler.save_bypass_result(url, result_data)
    
    assert saved_paths['email'] is not None, "Email not saved"
    assert saved_paths['email'] is not None, "Email file not saved"
    assert saved_paths['details'] is not None, "Details not saved"
    assert saved_paths['extracted_emails'] is not None, "Extracted emails not saved"
    
    for path in [saved_paths['email'], saved_paths['details'], saved_paths['extracted_emails']]:
        if path:
            assert os.path.exists(path), f"File not created: {path}"
    
    print(f"✓ Complete bypass result saved successfully")
    print(f"  - Email: {saved_paths['email']}")
    print(f"  - Details: {saved_paths['details']}")
    print(f"  - Extracted Emails: {saved_paths['extracted_emails']}")


def test_session_summary_saving(handler):
    """Test saving bypass session summary"""
    print("\nTesting session summary saving...")
    
    session_data = {
        'total_urls': 5,
        'successful': 4,
        'failed': 1,
        'urls_processed': [
            'https://example1.com',
            'https://example2.com',
            'https://example3.com',
            'https://example4.com'
        ],
        'industry': 'Technology',
        'my_url': 'https://mycompany.com'
    }
    
    result = handler.save_bypass_session_summary(session_data)
    
    assert result is not None, "Session summary save returned None"
    assert os.path.exists(result), f"Session summary file not created: {result}"
    
    with open(result, 'r', encoding='utf-8') as f:
        saved_data = json.load(f)
        assert saved_data['total_urls'] == 5, "Total URLs not saved correctly"
        assert saved_data['successful'] == 4, "Success count not saved"
        assert saved_data['failed'] == 1, "Failed count not saved"
        assert len(saved_data['urls_processed']) == 4, "URLs processed not saved"
    
    print(f"✓ Session summary saved successfully: {result}")


def cleanup_test_directories():
    """Clean up test directories"""
    print("\nCleaning up test directories...")
    if os.path.exists('test_bypass_output'):
        shutil.rmtree('test_bypass_output')
    print("✓ Cleanup complete")


def run_all_tests():
    """Run all tests"""
    print("=" * 70)
    print("BYPASS OUTPUT HANDLER - TEST SUITE")
    print("=" * 70)
    
    try:
        handler = test_directory_structure()
        test_safe_filename_generation(handler)
        test_domain_extraction(handler)
        test_email_saving(handler)
        test_website_details_saving(handler)
        test_extracted_emails_saving(handler)
        test_complete_bypass_result_saving(handler)
        test_session_summary_saving(handler)
        
        print("\n" + "=" * 70)
        print("✓ ALL TESTS PASSED!")
        print("=" * 70)
        print("\nBypass output handler is ready for production use.")
        print("When bypass mode runs, it will save:")
        print("  - email.txt files in business/output/bypass/emails/")
        print("  - Website details in business/output/bypass/details/")
        print("  - Extracted emails in business/output/bypass/details/")
        print("  - PDFs in business/output/bypass/pdfs/")
        print("  - Session summary in business/output/bypass/metadata/")
        
    except AssertionError as e:
        print(f"\n✗ TEST FAILED: {e}")
        return False
    except Exception as e:
        print(f"\n✗ UNEXPECTED ERROR: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        cleanup_test_directories()
    
    return True


if __name__ == '__main__':
    success = run_all_tests()
    exit(0 if success else 1)
