import json
import os
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any, Optional, Tuple
from collections import defaultdict, Counter
import gspread
from google.oauth2.service_account import Credentials

logger = logging.getLogger(__name__)

SCOPES = [
    'https://www.googleapis.com/auth/spreadsheets',
    'https://www.googleapis.com/auth/drive'
]

METRICS_FILE = 'analytics_metrics.json'


class AdvancedAnalyticsEngine:
    """
    Advanced analytics engine for B2B lead generation.
    Tracks: lead quality, conversion metrics, engagement, industry trends, ROI.
    """
    
    def __init__(self):
        self.metrics = self._load_metrics()
        
    def _load_metrics(self) -> Dict[str, Any]:
        """Load metrics from file"""
        try:
            if os.path.exists(METRICS_FILE):
                with open(METRICS_FILE, 'r') as f:
                    return json.load(f)
        except Exception as e:
            logger.warning(f"Could not load metrics: {e}")
        
        return {
            'leads': [],
            'runs': [],
            'conversions': [],
            'email_opens': [],
            'created_at': datetime.now(timezone.utc).isoformat()
        }
    
    def _save_metrics(self):
        """Save metrics to file"""
        try:
            with open(METRICS_FILE, 'w') as f:
                json.dump(self.metrics, f, indent=2)
        except Exception as e:
            logger.warning(f"Could not save metrics: {e}")
    
    def record_lead(self, 
                   url: str,
                   industry: str,
                   quality_score: float = None,
                   email_sent: bool = False,
                   pdf_generated: bool = False,
                   company_size: str = "unknown",
                   status: str = "new") -> bool:
        """
        Record a lead with metrics
        
        Args:
            url: Lead company URL
            industry: Detected industry
            quality_score: Lead quality 0-100
            email_sent: Whether email was sent
            pdf_generated: Whether PDF was created
            company_size: Estimated company size
            status: Lead status (new, contacted, converted, etc)
        """
        try:
            if not quality_score:
                quality_score = self._calculate_quality_score(url, industry)
            
            lead_record = {
                'url': url,
                'industry': industry,
                'quality_score': quality_score,
                'email_sent': email_sent,
                'pdf_generated': pdf_generated,
                'company_size': company_size,
                'status': status,
                'created_at': datetime.now(timezone.utc).isoformat(),
                'last_updated': datetime.now(timezone.utc).isoformat(),
                'email_opens': 0,
                'link_clicks': 0,
                'conversion_value': 0
            }
            
            self.metrics['leads'].append(lead_record)
            self._save_metrics()
            return True
        except Exception as e:
            logger.error(f"Error recording lead: {e}")
            return False
    
    def _calculate_quality_score(self, url: str, industry: str) -> float:
        """
        Calculate lead quality score (0-100)
        
        Factors:
        - Industry relevance (20 points)
        - URL quality signals (20 points)
        - Domain age/authority (20 points)
        - Tech stack indicators (20 points)
        - Company size signals (20 points)
        """
        score = 50.0  # Base score
        
        url_lower = url.lower()
        
        # Industry signal (0-20 points)
        high_value_industries = [
            'law firms', 'finance', 'healthcare', 'tech', 'consulting',
            'accounting', 'real estate', 'banking'
        ]
        if any(ind in industry.lower() for ind in high_value_industries):
            score += 10
        
        # URL quality signals (0-20 points)
        if url.startswith('https'):
            score += 5
        if not url.endswith('.tk') and not url.endswith('.ml'):
            score += 5
        if any(domain in url_lower for domain in ['inc.com', 'llc.com', 'corp.com']):
            score += 5
        
        # Domain signals (0-20 points)
        if 'www.' in url_lower:
            score += 5
        parts = url.split('.')
        if len(parts) >= 3:
            score += 5
        
        # Tech stack indicators (0-20 points)
        tech_indicators = ['api', 'platform', 'software', 'saas', 'cloud', 'digital']
        if any(tech in industry.lower() for tech in tech_indicators):
            score += 10
        
        return min(100, max(0, score))
    
    def record_conversion(self,
                         url: str,
                         conversion_type: str = "email_response",
                         value: float = 100.0) -> bool:
        """
        Record a conversion event
        
        Args:
            url: Lead URL
            conversion_type: Type of conversion (email_response, meeting_booked, deal_closed)
            value: Estimated value of conversion
        """
        try:
            conversion = {
                'url': url,
                'type': conversion_type,
                'value': value,
                'timestamp': datetime.now(timezone.utc).isoformat()
            }
            
            self.metrics['conversions'].append(conversion)
            
            # Update lead record
            for lead in self.metrics['leads']:
                if lead['url'] == url:
                    lead['status'] = 'converted'
                    lead['conversion_value'] += value
                    break
            
            self._save_metrics()
            return True
        except Exception as e:
            logger.error(f"Error recording conversion: {e}")
            return False
    
    def record_email_open(self, url: str) -> bool:
        """Record email open event"""
        try:
            email_event = {
                'url': url,
                'timestamp': datetime.now(timezone.utc).isoformat(),
                'type': 'open'
            }
            
            self.metrics['email_opens'].append(email_event)
            
            # Update lead
            for lead in self.metrics['leads']:
                if lead['url'] == url:
                    lead['email_opens'] += 1
                    break
            
            self._save_metrics()
            return True
        except Exception as e:
            logger.error(f"Error recording email open: {e}")
            return False
    
    def record_link_click(self, url: str) -> bool:
        """Record email link click event"""
        try:
            for lead in self.metrics['leads']:
                if lead['url'] == url:
                    lead['link_clicks'] += 1
                    break
            
            self._save_metrics()
            return True
        except Exception as e:
            logger.error(f"Error recording link click: {e}")
            return False
    
    def record_run(self, 
                  run_id: str,
                  leads_found: int,
                  leads_processed: int,
                  duplicates_skipped: int,
                  duration_seconds: float) -> bool:
        """Record a generation run"""
        try:
            run = {
                'id': run_id,
                'timestamp': datetime.now(timezone.utc).isoformat(),
                'leads_found': leads_found,
                'leads_processed': leads_processed,
                'duplicates_skipped': duplicates_skipped,
                'duration_seconds': duration_seconds,
                'efficiency': (leads_processed / duration_seconds) if duration_seconds > 0 else 0
            }
            
            self.metrics['runs'].append(run)
            self._save_metrics()
            return True
        except Exception as e:
            logger.error(f"Error recording run: {e}")
            return False
    
    def get_lead_quality_distribution(self) -> Dict[str, int]:
        """Get distribution of leads by quality tier"""
        distribution = {
            'excellent': 0,  # 80-100
            'good': 0,       # 60-79
            'fair': 0,       # 40-59
            'poor': 0        # 0-39
        }
        
        for lead in self.metrics['leads']:
            score = lead.get('quality_score', 50)
            if score >= 80:
                distribution['excellent'] += 1
            elif score >= 60:
                distribution['good'] += 1
            elif score >= 40:
                distribution['fair'] += 1
            else:
                distribution['poor'] += 1
        
        return distribution
    
    def get_industry_performance(self) -> Dict[str, Dict[str, Any]]:
        """Get performance metrics by industry"""
        industries = defaultdict(lambda: {
            'total_leads': 0,
            'avg_quality': 0,
            'conversion_rate': 0,
            'avg_email_opens': 0,
            'total_value': 0
        })
        
        for lead in self.metrics['leads']:
            industry = lead.get('industry', 'Unknown')
            industries[industry]['total_leads'] += 1
            industries[industry]['avg_quality'] += lead.get('quality_score', 50)
            industries[industry]['total_value'] += lead.get('conversion_value', 0)
            industries[industry]['avg_email_opens'] += lead.get('email_opens', 0)
        
        # Calculate averages
        for industry in industries:
            total = industries[industry]['total_leads']
            if total > 0:
                industries[industry]['avg_quality'] = round(
                    industries[industry]['avg_quality'] / total, 1
                )
                industries[industry]['avg_email_opens'] = round(
                    industries[industry]['avg_email_opens'] / total, 1
                )
                
                # Conversion rate (converted leads / total)
                converted = sum(
                    1 for lead in self.metrics['leads']
                    if lead.get('industry') == industry and lead.get('status') == 'converted'
                )
                industries[industry]['conversion_rate'] = round(
                    (converted / total * 100), 1
                )
        
        return dict(industries)
    
    def get_conversion_metrics(self) -> Dict[str, Any]:
        """Get conversion metrics"""
        total_leads = len(self.metrics['leads'])
        converted_leads = sum(
            1 for lead in self.metrics['leads']
            if lead.get('status') == 'converted'
        )
        total_value = sum(
            lead.get('conversion_value', 0) for lead in self.metrics['leads']
        )
        
        return {
            'total_leads': total_leads,
            'converted_leads': converted_leads,
            'conversion_rate': round((converted_leads / total_leads * 100), 1) if total_leads > 0 else 0,
            'total_value': total_value,
            'avg_value_per_lead': round(total_value / total_leads, 2) if total_leads > 0 else 0,
            'avg_value_per_conversion': round(total_value / converted_leads, 2) if converted_leads > 0 else 0
        }
    
    def get_email_engagement_metrics(self) -> Dict[str, Any]:
        """Get email engagement metrics"""
        total_emails_sent = sum(
            1 for lead in self.metrics['leads']
            if lead.get('email_sent', False)
        )
        total_opens = sum(
            lead.get('email_opens', 0) for lead in self.metrics['leads']
        )
        total_clicks = sum(
            lead.get('link_clicks', 0) for lead in self.metrics['leads']
        )
        
        return {
            'total_emails_sent': total_emails_sent,
            'total_opens': total_opens,
            'open_rate': round((total_opens / total_emails_sent * 100), 1) if total_emails_sent > 0 else 0,
            'total_clicks': total_clicks,
            'click_rate': round((total_clicks / total_emails_sent * 100), 1) if total_emails_sent > 0 else 0,
            'avg_opens_per_email': round(total_opens / total_emails_sent, 1) if total_emails_sent > 0 else 0
        }
    
    def get_run_performance(self) -> Dict[str, Any]:
        """Get performance metrics for recent runs"""
        if not self.metrics['runs']:
            return {
                'total_runs': 0,
                'total_leads_found': 0,
                'total_leads_processed': 0,
                'total_duplicates_skipped': 0,
                'avg_efficiency': 0,
                'recent_runs': []
            }
        
        total_leads_found = sum(r.get('leads_found', 0) for r in self.metrics['runs'])
        total_leads_processed = sum(r.get('leads_processed', 0) for r in self.metrics['runs'])
        total_duplicates = sum(r.get('duplicates_skipped', 0) for r in self.metrics['runs'])
        avg_efficiency = sum(r.get('efficiency', 0) for r in self.metrics['runs']) / len(self.metrics['runs'])
        
        recent_runs = self.metrics['runs'][-10:]
        
        return {
            'total_runs': len(self.metrics['runs']),
            'total_leads_found': total_leads_found,
            'total_leads_processed': total_leads_processed,
            'total_duplicates_skipped': total_duplicates,
            'avg_efficiency': round(avg_efficiency, 2),
            'recent_runs': recent_runs
        }
    
    def get_roi_analysis(self, cost_per_lead: float = 5.0, avg_deal_value: float = 10000.0) -> Dict[str, Any]:
        """
        Analyze ROI based on metrics
        
        Args:
            cost_per_lead: Estimated cost per lead (API calls, etc)
            avg_deal_value: Average deal value
        """
        conversions = self.get_conversion_metrics()
        total_leads = conversions['total_leads']
        converted = conversions['converted_leads']
        total_revenue = conversions['total_value']
        
        total_cost = total_leads * cost_per_lead
        
        return {
            'total_cost': round(total_cost, 2),
            'total_revenue': total_revenue,
            'roi': round(((total_revenue - total_cost) / total_cost * 100), 1) if total_cost > 0 else 0,
            'roi_percentage': round(((total_revenue / total_cost) * 100), 1) if total_cost > 0 else 0,
            'cost_per_conversion': round(total_cost / converted, 2) if converted > 0 else 0,
            'revenue_per_lead': round(total_revenue / total_leads, 2) if total_leads > 0 else 0,
            'payback_period_leads': round(total_leads / converted, 1) if converted > 0 else 0
        }
    
    def get_time_series_data(self, days: int = 30) -> Dict[str, List]:
        """Get time-series data for the last N days"""
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)
        
        daily_data = defaultdict(lambda: {
            'leads': 0,
            'conversions': 0,
            'email_opens': 0,
            'date': None
        })
        
        for lead in self.metrics['leads']:
            created = datetime.fromisoformat(lead['created_at'])
            if created >= cutoff_date:
                date_key = created.strftime('%Y-%m-%d')
                daily_data[date_key]['leads'] += 1
                daily_data[date_key]['date'] = date_key
                
                if lead.get('status') == 'converted':
                    daily_data[date_key]['conversions'] += 1
                
                daily_data[date_key]['email_opens'] += lead.get('email_opens', 0)
        
        return {
            'timeline': sorted(daily_data.items()),
            'total_days': len(daily_data)
        }
    
    def get_comprehensive_report(self) -> Dict[str, Any]:
        """Generate comprehensive analytics report"""
        return {
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'summary': {
                'total_leads': len(self.metrics['leads']),
                'total_runs': len(self.metrics['runs']),
                'total_conversions': len([l for l in self.metrics['leads'] if l.get('status') == 'converted'])
            },
            'quality': self.get_lead_quality_distribution(),
            'industry_performance': self.get_industry_performance(),
            'conversions': self.get_conversion_metrics(),
            'email_engagement': self.get_email_engagement_metrics(),
            'run_performance': self.get_run_performance(),
            'roi': self.get_roi_analysis(),
            'time_series': self.get_time_series_data(days=90)
        }
    
    def export_to_csv(self, filepath: str = 'analytics_export.csv') -> bool:
        """Export leads to CSV"""
        try:
            import csv
            
            with open(filepath, 'w', newline='') as f:
                if not self.metrics['leads']:
                    return True
                
                writer = csv.DictWriter(f, fieldnames=self.metrics['leads'][0].keys())
                writer.writeheader()
                writer.writerows(self.metrics['leads'])
            
            logger.info(f"Analytics exported to {filepath}")
            return True
        except Exception as e:
            logger.error(f"Error exporting to CSV: {e}")
            return False
    
    def get_high_quality_leads(self, min_score: float = 75.0) -> List[Dict[str, Any]]:
        """Get all high-quality leads"""
        return [
            lead for lead in self.metrics['leads']
            if lead.get('quality_score', 0) >= min_score
        ]
    
    def get_at_risk_leads(self) -> List[Dict[str, Any]]:
        """Get leads with low engagement or quality"""
        return [
            lead for lead in self.metrics['leads']
            if lead.get('email_opens', 0) == 0 and lead.get('quality_score', 50) < 60
        ]


analytics_engine = AdvancedAnalyticsEngine()
