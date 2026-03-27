import requests
from bs4 import BeautifulSoup
import google.generativeai as genai
from typing import Dict, Optional
import logging
import os
import json
import time
import re

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_GEMINI_API_KEY = os.getenv('GOOGLE_GEMINI_API_KEY') or os.getenv('GOOGLE_API_KEY')
genai.configure(api_key=_GEMINI_API_KEY)
model = genai.GenerativeModel('gemini-2.0-flash')


def extract_clean_text(html: str) -> str:
    """
    Extract clean text from HTML content using BeautifulSoup.
    
    Args:
        html: Raw HTML string
        
    Returns:
        Clean text extracted from HTML
    """
    soup = BeautifulSoup(html, 'html.parser')
    
    for script in soup(["script", "style"]):
        script.decompose()
    
    text = soup.get_text(separator='\n', strip=True)
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    return '\n'.join(lines[:1000])


def _guess_industry(text: str) -> str:
    t = (text or "").lower()
    rules = [
        (r"\bgaming|game|esports|video game|game studio|game dev|game engine|unity|unreal|multiplayer|vr game\b", "gaming"),
        (r"\blaw|legal|attorney|litigation|firm\b", "law firms"),
        (r"\brestaurant|cafe|bistro|menu|dining\b", "restaurants"),
        (r"\bclinic|hospital|healthcare|medical|patient\b", "healthcare"),
        (r"\bbank|financ|accounting|tax|audit|ledger|payroll\b", "finance"),
        (r"\bsoftware|saas|cloud|devops|api|platform\b", "tech startups"),
        (r"\bschool|education|university|college|learning\b", "education"),
        (r"\breal estate|realtor|brokerage|property|mortgage\b", "real estate"),
        (r"\becommerce|shop|store|retail|cart|checkout\b", "e-commerce"),
        (r"\bmarketing|advertising|seo|campaign|brand\b", "marketing"),
        (r"\bconstruction|contractor|builder|architect\b", "construction"),
        (r"\bmanufactur|factory|supplier|supply chain\b", "manufacturing"),
        (r"\btravel|hotel|tour|booking|flight\b", "travel"),
        (r"\bnon[- ]?profit|charity|ngo\b", "non-profit"),
    ]
    for pat, label in rules:
        if re.search(pat, t):
            return label
    return "unknown"


def analyze_website(url: str, user_description: str = "") -> Dict[str, Optional[str]]:
    """
    Analyze a website to extract business summary and target industry.

    Args:
        url: Website URL to analyze
        user_description: Optional user-provided description of the business to improve industry detection

    Returns:
        Dictionary containing 'summary', 'industry', and 'extracted_text' keys
    """
    try:
        if not url.startswith('http'):
            url = 'https://' + url

        logger.info(f"Fetching website: {url}")
        response = requests.get(url, timeout=10, headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        response.raise_for_status()

        clean_text = extract_clean_text(response.text)

        if not clean_text or len(clean_text.strip()) < 50:
            logger.warning(f"Insufficient content extracted from {url}")
            return {
                "summary": "Unable to extract sufficient content",
                "industry": "unknown",
                "extracted_text": clean_text or ""
            }

        logger.info(f"Analyzing content from {url} with Google Gemini")

        analysis_prompt = f"""Based on the following website text, provide:
1. A brief summary (2-3 sentences) of the company's main services and value proposition
2. The primary target customer industry (e.g., 'law firms', 'restaurants', 'healthcare', 'tech startups')

Format your response as JSON with 'summary' and 'industry' keys.

Website text:
{clean_text}"""

        # Try once, retry on quota with delay if provided
        attempts = 0
        while True:
            attempts += 1
            try:
                ai_resp = model.generate_content(analysis_prompt)
                response_text = ai_resp.text
                break
            except Exception as e:
                msg = str(e)
                if attempts < 2 and ("quota" in msg.lower() or "429" in msg):
                    delay = 10
                    # Try to parse suggested delay
                    m = re.search(r"retry_delay\s*\{\s*seconds:\s*(\d+)", msg)
                    if m:
                        delay = int(m.group(1))
                    time.sleep(delay)
                    continue
                logger.error(f"Error analyzing {url}: {e}")
                # Fallback: heuristic industry + truncated summary
                # First try to detect from user description, then from website content
                guessed = _guess_industry(user_description) if user_description else "unknown"
                if guessed == "unknown":
                    guessed = _guess_industry(clean_text)
                summary_fb = "\n".join(clean_text.splitlines()[:10])[:600]
                return {"summary": summary_fb or "Analysis unavailable", "industry": guessed, "extracted_text": clean_text}

        try:
            result = json.loads(response_text)
            ai_industry = result.get("industry", "unknown").lower()

            # If AI detected "unknown" but user provided description, try to detect from that
            if ai_industry == "unknown" and user_description:
                ai_industry = _guess_industry(user_description)

            return {
                "summary": result.get("summary", ""),
                "industry": ai_industry,
                "extracted_text": clean_text
            }
        except json.JSONDecodeError:
            try:
                start = response_text.find('{')
                end = response_text.rfind('}') + 1
                if start >= 0 and end > start:
                    json_str = response_text[start:end]
                    result = json.loads(json_str)
                    ai_industry = result.get("industry", "unknown").lower()
                    if ai_industry == "unknown" and user_description:
                        ai_industry = _guess_industry(user_description)
                    return {
                        "summary": result.get("summary", ""),
                        "industry": ai_industry,
                        "extracted_text": clean_text
                    }
            except:
                pass

            industry = _guess_industry(user_description) if user_description else "unknown"
            if industry == "unknown":
                industry = _guess_industry(clean_text)
            summary = response_text[:200] or "Analysis unavailable"

            lines = response_text.split('\n')
            for line in lines:
                if 'industry' in line.lower():
                    match = line.split(':', 1)
                    if len(match) > 1:
                        industry = match[1].strip().strip('"\'').lower() or industry
                        break

            return {
                "summary": summary,
                "industry": industry,
                "extracted_text": clean_text
            }

    except requests.exceptions.RequestException as e:
        logger.error(f"Error fetching {url}: {e}")
        return {
            "summary": f"Error fetching website: {str(e)}",
            "industry": "unknown",
            "extracted_text": ""
        }
    except Exception as e:
        logger.error(f"Error analyzing {url}: {e}")
        return {
            "summary": f"Error analyzing website: {str(e)}",
            "industry": "unknown",
            "extracted_text": ""
        }
