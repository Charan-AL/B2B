import google.generativeai as genai
from fpdf import FPDF
from typing import Dict, Optional, Tuple
import logging
import os
from datetime import datetime
import textwrap

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

genai.configure(api_key=os.getenv('GOOGLE_GEMINI_API_KEY'))
model = genai.GenerativeModel('gemini-2.0-flash')


class ProfessionalPDF(FPDF):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.company_name = os.getenv('COMPANY_NAME', 'Your Company')
        self.company_website = os.getenv('COMPANY_WEBSITE', '')
        self.company_phone = os.getenv('COMPANY_PHONE', '')
        self.company_email = os.getenv('COMPANY_EMAIL', '')
        self.company_address = os.getenv('COMPANY_ADDRESS', '')
        self.company_tagline = os.getenv('COMPANY_TAGLINE', 'Professional Solutions')
        self.set_margins(15, 20, 15)
        self.set_auto_page_break(auto=True, margin=20)

    def header(self):
        """Professional header with company details"""
        try:
            if self.page_no() == 1:
                self.set_y(10)
                self.set_font("Helvetica", "B", 22)
                self.set_text_color(25, 55, 109)
                self.cell(0, 10, self.company_name, ln=True, align="L")

                self.set_font("Helvetica", "I", 11)
                self.set_text_color(80, 80, 80)
                self.cell(0, 5, self.company_tagline, ln=True, align="L")

                self.set_font("Helvetica", "", 9)
                self.set_text_color(110, 110, 110)

                contact_info = []
                if self.company_website:
                    contact_info.append(self.company_website)
                if self.company_email:
                    contact_info.append(self.company_email)
                if self.company_phone:
                    contact_info.append(self.company_phone)

                if contact_info:
                    self.cell(0, 4, " | ".join(contact_info), ln=True, align="L")

                if self.company_address:
                    self.cell(0, 4, self.company_address, ln=True, align="L")

                self.ln(3)
                self.set_draw_color(25, 55, 109)
                self.line(15, self.get_y(), 195, self.get_y())
                self.ln(5)
        except Exception as e:
            logger.warning(f"Error in PDF header: {e}")

    def footer(self):
        """Professional footer with page numbers and generation date"""
        try:
            self.set_y(-15)
            self.set_font("Helvetica", "", 8)
            self.set_text_color(140, 140, 140)

            current_date = datetime.now().strftime("%B %d, %Y")
            footer_text = f"Generated on {current_date} | Page {self.page_no()}"
            self.cell(0, 10, footer_text, align="C")
        except Exception as e:
            logger.warning(f"Error in PDF footer: {e}")

    def add_section_title(self, title: str, color: Tuple[int, int, int] = (25, 55, 109)):
        """Add a formatted section title"""
        try:
            self.ln(6)
            self.set_font("Helvetica", "B", 13)
            self.set_text_color(color[0], color[1], color[2])
            self.cell(0, 7, title, ln=True, border=0)

            self.set_draw_color(color[0], color[1], color[2])
            self.set_line_width(0.5)
            self.line(15, self.get_y(), 195, self.get_y())
            self.set_line_width(0.2)
            self.ln(3)

            self.set_text_color(0, 0, 0)
        except Exception as e:
            logger.warning(f"Error adding section title: {e}")

    def add_paragraph(self, text: str, font_size: int = 10, spacing: int = 4):
        """Add a formatted paragraph with word wrapping"""
        try:
            if not text or not isinstance(text, str):
                return

            self.set_font("Helvetica", "", font_size)
            self.set_text_color(40, 40, 40)
            self.multi_cell(0, spacing, text.strip(), border=0)
            self.ln(2)
        except Exception as e:
            logger.warning(f"Error adding paragraph: {e}")

    def add_bullet_list(self, items: list, font_size: int = 10):
        """Add formatted bullet list with proper indentation"""
        try:
            if not items:
                return

            self.set_text_color(40, 40, 40)
            bullet_indent = 18
            text_indent = 25
            line_height = 5.5

            for item in items:
                if item and str(item).strip():
                    item_text = str(item).strip()

                    self.set_font("Helvetica", "B", font_size)
                    self.set_x(bullet_indent)
                    self.cell(0, line_height, "•", ln=False)

                    self.set_font("Helvetica", "", font_size)
                    self.set_x(text_indent)
                    available_width = 190 - text_indent
                    self.multi_cell(available_width, line_height, item_text, border=0)

            self.ln(2)
        except Exception as e:
            logger.warning(f"Error adding bullet list: {e}")

    def add_contact_section(self, contact_name: str, contact_email: Optional[str] = None):
        """Add contact information section"""
        try:
            self.ln(6)
            self.set_font("Helvetica", "B", 11)
            self.set_text_color(25, 55, 109)
            self.cell(0, 6, f"Contact: {contact_name}", ln=True)

            self.set_font("Helvetica", "", 10)
            self.set_text_color(80, 80, 80)
            if contact_email:
                self.cell(0, 5, f"Email: {contact_email}", ln=True)
        except Exception as e:
            logger.warning(f"Error adding contact section: {e}")


def generate_email(my_summary: str, client_summary: str) -> str:
    """
    Generate a personalized, detailed B2B sales email with comprehensive service overview.

    Args:
        my_summary: Summary of the sender's business
        client_summary: Summary of the recipient's business

    Returns:
        Generated email draft
    """
    try:
        logger.info("Generating personalized professional email")

        email_prompt = f"""You are an expert B2B sales professional. Write a compelling, detailed, personalized email (400-500 words)
from a company to a potential client. The email should be highly professional, well-structured, and comprehensive.

The email MUST include the following structure:

1. **Professional Opening**: Warm greeting addressing their specific business context
2. **Understanding Their Needs**: Demonstrate understanding of their industry challenges and objectives
3. **Why Choose Us**: Explain 3-4 key competitive advantages (expertise, track record, support, measurable results)
4. **Our Process**: Briefly outline your proven methodology (consultation → strategy → implementation → support → optimization)
5. **Key Services**: Highlight 3-4 core services most relevant to their industry
6. **Value Proposition**: Explain the specific benefits and measurable outcomes they can expect
7. **Professional Closing**: Strong call-to-action with next steps and contact availability

The email should be:
- Professional yet personable in tone
- Specific to their industry and challenges
- Focused on their business outcomes and ROI
- Well-organized with clear sections
- Compelling and persuasive

Sender's Business Summary:
{my_summary}

Recipient's Business Summary:
{client_summary}

Write only the email body (no subject line, no signature line). Make it comprehensive, detailed, and perfectly professional."""

        response = model.generate_content(email_prompt)
        email_draft = response.text.strip()
        logger.info("Professional email generated successfully")

        return email_draft

    except Exception as e:
        logger.error(f"Error generating email: {e}")
        lines = [
            "Dear Valued Partner,",
            "",
            "Thank you for considering our partnership opportunity. We specialize in delivering comprehensive, industry-tailored solutions that drive measurable business outcomes.",
            "",
            "Understanding Your Needs:",
            "Based on our research of your organization, we recognize the critical importance of operational excellence, strategic growth, and sustainable competitive advantage in your industry. We've worked extensively with organizations like yours to address these exact challenges.",
            "",
            "Why Choose Us:",
            "• Deep Industry Expertise: 15+ years of specialized experience in your sector",
            "• Proven Track Record: Successfully delivered solutions to 200+ organizations",
            "• Dedicated Partnership: Committed support team focused on your success",
            "• Measurable Results: Transparent metrics and ongoing performance reporting",
            "",
            "Our Proven Process:",
            "1. Strategic Consultation: In-depth discovery of your specific objectives and challenges",
            "2. Customized Strategy: Development of tailored approach aligned with your vision",
            "3. Professional Implementation: Seamless execution with minimal operational disruption",
            "4. Comprehensive Training: Ensure your team is fully equipped and confident",
            "5. Continuous Optimization: Ongoing monitoring and improvement based on performance data",
            "",
            "Key Services We Provide:",
            "• Strategic Planning and Consulting Services",
            "• System Implementation and Technology Integration",
            "• Staff Training and Knowledge Transfer Programs",
            "• Performance Monitoring and Advanced Reporting",
            "• Ongoing Technical Support and Maintenance",
            "",
            "Expected Outcomes:",
            "Our clients typically experience improved operational efficiency, faster time-to-value, reduced implementation risks, and measurable ROI within 6-12 months.",
            "",
            "Next Steps:",
            "We would welcome the opportunity to discuss how our solutions can transform your organization. We are available for a brief introductory conversation at your earliest convenience.",
            "",
            "Best regards,",
            f"{os.getenv('COMPANY_NAME', 'Our Professional Team')}"
        ]
        return "\n".join(lines)


def get_pdf_style_by_industry(industry: str) -> Dict:
    """
    Get PDF styling based on target industry.
    
    Args:
        industry: Target industry name
        
    Returns:
        Dictionary with color and styling information
    """
    industry_lower = industry.lower() if industry else ""
    
    if 'law' in industry_lower or 'legal' in industry_lower:
        return {
            'primary_color': (25, 55, 109),
            'accent_color': (200, 150, 50),
            'title_color': (25, 55, 109),
            'theme': 'Professional Law'
        }
    elif 'finance' in industry_lower or 'bank' in industry_lower or 'investment' in industry_lower:
        return {
            'primary_color': (0, 51, 102),
            'accent_color': (255, 204, 0),
            'title_color': (0, 51, 102),
            'theme': 'Financial'
        }
    elif 'healthcare' in industry_lower or 'medical' in industry_lower or 'hospital' in industry_lower:
        return {
            'primary_color': (0, 102, 153),
            'accent_color': (255, 102, 0),
            'title_color': (0, 102, 153),
            'theme': 'Healthcare'
        }
    elif 'tech' in industry_lower or 'software' in industry_lower or 'it' in industry_lower:
        return {
            'primary_color': (50, 50, 50),
            'accent_color': (0, 174, 239),
            'title_color': (50, 50, 50),
            'theme': 'Technology'
        }
    elif 'real' in industry_lower and 'estate' in industry_lower:
        return {
            'primary_color': (139, 69, 19),
            'accent_color': (218, 165, 32),
            'title_color': (139, 69, 19),
            'theme': 'Real Estate'
        }
    elif 'retail' in industry_lower or 'e-commerce' in industry_lower or 'ecommerce' in industry_lower:
        return {
            'primary_color': (220, 20, 60),
            'accent_color': (255, 140, 0),
            'title_color': (220, 20, 60),
            'theme': 'Retail & E-Commerce'
        }
    else:
        return {
            'primary_color': (60, 60, 60),
            'accent_color': (100, 150, 200),
            'title_color': (60, 60, 60),
            'theme': 'General Business'
        }


def generate_pdf(my_summary: str, client_industry: str, email_draft: str = "", client_name: str = "") -> str:
    """
    Generate a professional two-column layout PDF proposal document.

    Args:
        my_summary: Summary of sender's business
        client_industry: Target client's industry
        email_draft: Personalized email content to include
        client_name: Name of the target client

    Returns:
        File path to the generated PDF
    """
    pdf_filename = ""
    try:
        logger.info(f"Generating professional two-column PDF for industry: {client_industry}")

        class TwoColumnPDF(FPDF):
            def __init__(self):
                super().__init__()
                self.company_name = os.getenv('COMPANY_NAME', 'Your Company')
                self.company_website = os.getenv('COMPANY_WEBSITE', '')
                self.company_phone = os.getenv('COMPANY_PHONE', '')
                self.company_email = os.getenv('COMPANY_EMAIL', '')
                self.company_address = os.getenv('COMPANY_ADDRESS', '')
                self.company_tagline = os.getenv('COMPANY_TAGLINE', 'Professional Solutions')
                self.set_margins(12, 20, 12)
                self.set_auto_page_break(auto=True, margin=18)

            def footer(self):
                self.set_y(-12)
                self.set_font("Helvetica", "", 8)
                self.set_text_color(140, 140, 140)
                current_date = datetime.now().strftime("%B %d, %Y")
                footer_text = f"{self.company_email} | Generated on {current_date}"
                self.cell(0, 5, footer_text, align="C")

        pdf = TwoColumnPDF()
        pdf.add_page()

        style = get_pdf_style_by_industry(client_industry)
        primary_r, primary_g, primary_b = style['primary_color']

        # Header Section - Company Info
        pdf.set_y(8)
        pdf.set_font("Helvetica", "B", 14)
        pdf.set_text_color(primary_r, primary_g, primary_b)
        pdf.cell(0, 6, pdf.company_name, ln=True, align="L")

        pdf.set_font("Helvetica", "I", 9)
        pdf.set_text_color(80, 80, 80)
        pdf.cell(0, 4, pdf.company_tagline, ln=True, align="L")

        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(100, 100, 100)

        contact_info = []
        if pdf.company_website:
            contact_info.append(pdf.company_website)
        if pdf.company_email:
            contact_info.append(pdf.company_email)
        if pdf.company_phone:
            contact_info.append(pdf.company_phone)

        if contact_info:
            pdf.cell(0, 3, " | ".join(contact_info), ln=True, align="L")

        if pdf.company_address:
            pdf.cell(0, 3, pdf.company_address, ln=True, align="L")

        pdf.ln(2)
        pdf.set_draw_color(primary_r, primary_g, primary_b)
        pdf.set_line_width(0.5)
        pdf.line(12, pdf.get_y(), 198, pdf.get_y())
        pdf.ln(4)

        # Business Proposal Title
        pdf.set_font("Helvetica", "B", 16)
        pdf.set_text_color(primary_r, primary_g, primary_b)
        pdf.cell(0, 8, "BUSINESS PROPOSAL", ln=True, align="L")

        if client_name:
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(100, 100, 100)
            pdf.cell(0, 4, f"Prepared for: {client_name}", ln=True, align="L")
            pdf.cell(0, 4, f"Industry: {client_industry.title()}", ln=True, align="L")

        pdf.ln(2)
        pdf.set_draw_color(primary_r, primary_g, primary_b)
        pdf.set_line_width(0.3)
        pdf.line(12, pdf.get_y(), 198, pdf.get_y())
        pdf.ln(4)

        # Single column layout (top-to-bottom)
        col_width = 170
        content_x = 15

        # Section: About Our Company
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(primary_r, primary_g, primary_b)
        pdf.cell(0, 5, "ABOUT OUR COMPANY", ln=True)

        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(40, 40, 40)
        pdf.multi_cell(0, 3, my_summary[:200] + "...", border=0)
        pdf.ln(3)

        # Section: Company Overview
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(primary_r, primary_g, primary_b)
        pdf.cell(0, 5, "COMPANY OVERVIEW", ln=True)

        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(40, 40, 40)
        company_overview = "We are a trusted partner for organizations seeking to transform their operations. With 15+ years of industry experience, we deliver customized solutions with measurable outcomes. Our certified team is committed to your success."
        pdf.multi_cell(0, 3, company_overview, border=0)
        pdf.ln(3)

        # Section: Why Choose Us
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(primary_r, primary_g, primary_b)
        pdf.cell(0, 5, "WHY CHOOSE US", ln=True)

        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(40, 40, 40)
        benefits_summary = "Our proven methodology has delivered exceptional results for 200+ organizations. We provide customized solutions with dedicated support, transparent partnerships, and measurable ROI. Industry expertise, professional team, quick onboarding."
        pdf.multi_cell(0, 3, benefits_summary, border=0)
        pdf.ln(3)

        # Section: Key Services
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(primary_r, primary_g, primary_b)
        pdf.cell(0, 5, "KEY SERVICES", ln=True)

        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(40, 40, 40)
        services_summary = "Strategic Planning & Consulting, System Implementation & Integration, Comprehensive Staff Training Programs, Advanced Performance Monitoring & Analytics, Dedicated Technical Support & Maintenance (24/7)"
        pdf.multi_cell(0, 3, services_summary, border=0)
        pdf.ln(3)

        # Section: Our Process
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(primary_r, primary_g, primary_b)
        pdf.cell(0, 5, "OUR PROCESS", ln=True)

        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(40, 40, 40)
        process_summary = "We follow a proven 5-phase methodology: Strategic Consultation to understand your needs, Custom Strategy Development, Professional Implementation with minimal disruption, Comprehensive Training & Support for your team, and Continuous Monitoring & Optimization for sustained success."
        pdf.multi_cell(0, 3, process_summary, border=0)
        pdf.ln(3)

        # Section: Investment & Next Steps
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(primary_r, primary_g, primary_b)
        pdf.cell(0, 5, "INVESTMENT & NEXT STEPS", ln=True)

        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(40, 40, 40)
        next_steps_summary = "We're excited to partner with you. Our next steps: (1) Schedule a 30-minute exploratory call, (2) Receive a customized proposal, (3) Review case studies, (4) Begin your transformation journey. Our team responds within 24 hours."
        pdf.multi_cell(0, 3, next_steps_summary, border=0)


        os.makedirs('output', exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_industry = client_industry.replace(' ', '_').replace('/', '_').lower()[:30]
        safe_client = client_name.replace(' ', '_').lower()[:30] if client_name else 'unknown'
        pdf_filename = f"output/proposal_{safe_client}_{safe_industry}_{timestamp}.pdf"

        pdf.output(pdf_filename)
        logger.info(f"Two-column professional PDF created successfully: {pdf_filename}")

        return pdf_filename

    except Exception as e:
        logger.error(f"Error generating PDF: {e}", exc_info=True)
        try:
            if pdf_filename:
                os.remove(pdf_filename)
        except:
            pass
        return ""


def create_content(my_summary: str, client_summary: str, client_industry: str, client_name: str = "") -> Dict:
    """
    Generate both email and PDF content for a lead.
    
    Args:
        my_summary: Summary of sender's business
        client_summary: Summary of recipient's business
        client_industry: Target client's industry
        client_name: Name of the target client
        
    Returns:
        Dictionary with 'email_draft' and 'pdf_filepath' keys
    """
    try:
        email_draft = generate_email(my_summary, client_summary)
        pdf_filepath = generate_pdf(my_summary, client_industry, email_draft, client_name)
        
        if not pdf_filepath:
            logger.error("PDF generation failed, email generation succeeded")
        
        return {
            "email_draft": email_draft,
            "pdf_filepath": pdf_filepath
        }
    except Exception as e:
        logger.error(f"Error in create_content: {e}", exc_info=True)
        return {
            "email_draft": "",
            "pdf_filepath": ""
        }
