#!/usr/bin/env python3
"""
Test script to verify professional PDF generation with error handling.
Run this to ensure PDF generation works without errors before using in production.
"""

import os
import sys
from datetime import datetime
from creator import generate_email, generate_pdf, create_content

def test_pdf_generation():
    """Test the PDF generation system with sample data"""
    
    print("=" * 70)
    print("TESTING PROFESSIONAL PDF GENERATION SYSTEM")
    print("=" * 70)
    
    my_summary = """We are a leading provider of digital transformation solutions for enterprises. 
With over 15 years of experience, we specialize in cloud migration, data analytics, 
and business process automation. Our team of certified experts has helped 200+ companies 
modernize their operations and achieve significant cost savings."""
    
    client_summary = """A mid-sized financial services company offering investment advisory 
and portfolio management services to high-net-worth individuals and institutions."""
    
    client_industry = "Finance"
    client_name = "Premier Investment Group"
    
    print("\n✓ Test Input Data:")
    print(f"  Client Name: {client_name}")
    print(f"  Industry: {client_industry}")
    print(f"  Summary Length: {len(client_summary)} characters")
    
    print("\n✓ Testing Email Generation...")
    try:
        email = generate_email(my_summary, client_summary)
        if email and len(email) > 50:
            print(f"  ✓ Email generated successfully ({len(email)} characters)")
            print(f"  Preview: {email[:100]}...")
        else:
            print(f"  ✗ Email generation failed or produced empty result")
            return False
    except Exception as e:
        print(f"  ✗ Error during email generation: {e}")
        return False
    
    print("\n✓ Testing PDF Generation...")
    try:
        pdf_path = generate_pdf(my_summary, client_industry, email, client_name)
        if pdf_path and os.path.exists(pdf_path):
            file_size = os.path.getsize(pdf_path)
            print(f"  ✓ PDF generated successfully")
            print(f"  File: {pdf_path}")
            print(f"  Size: {file_size} bytes")
            
            if file_size < 10000:
                print(f"  ⚠ Warning: PDF file size is very small ({file_size} bytes)")
            elif file_size > 5000000:
                print(f"  ⚠ Warning: PDF file size is very large ({file_size} bytes)")
            else:
                print(f"  ✓ File size within expected range")
        else:
            print(f"  ✗ PDF generation failed")
            return False
    except Exception as e:
        print(f"  ✗ Error during PDF generation: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    print("\n✓ Testing Complete Content Generation...")
    try:
        content = create_content(my_summary, client_summary, client_industry, client_name)
        
        email_draft = content.get("email_draft", "")
        pdf_filepath = content.get("pdf_filepath", "")
        
        if email_draft and pdf_filepath and os.path.exists(pdf_filepath):
            print(f"  ✓ Content generation successful")
            print(f"  Email draft: {len(email_draft)} characters")
            print(f"  PDF file: {os.path.getsize(pdf_filepath)} bytes")
        else:
            print(f"  ✗ Content generation failed")
            print(f"  Email: {bool(email_draft)}")
            print(f"  PDF: {bool(pdf_filepath)}")
            if pdf_filepath:
                print(f"  PDF exists: {os.path.exists(pdf_filepath)}")
            return False
    except Exception as e:
        print(f"  ✗ Error during content generation: {e}")
        return False
    
    print("\n" + "=" * 70)
    print("✓ ALL TESTS PASSED - PDF GENERATION SYSTEM IS WORKING PERFECTLY")
    print("=" * 70)
    print("\nConfiguration Summary:")
    print(f"  Company Name: {os.getenv('COMPANY_NAME', 'Not set')}")
    print(f"  Website: {os.getenv('COMPANY_WEBSITE', 'Not set')}")
    print(f"  Phone: {os.getenv('COMPANY_PHONE', 'Not set')}")
    print(f"  Email: {os.getenv('COMPANY_EMAIL', 'Not set')}")
    
    print("\nNext Steps:")
    print("  1. Update .env file with your actual company details")
    print("  2. Test with real lead data in the web dashboard")
    print("  3. Monitor output/ and result/ folders for generated PDFs")
    print("\n" + "=" * 70)
    
    return True


if __name__ == "__main__":
    try:
        from dotenv import load_dotenv
        load_dotenv()
        
        success = test_pdf_generation()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n✗ Test execution failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
