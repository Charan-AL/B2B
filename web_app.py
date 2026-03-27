import argparse
import threading
import queue
import json
import time
import webbrowser
from datetime import datetime, timezone
from typing import Dict, Any, Optional

from flask import Flask, Response, request, jsonify, render_template_string

from main_cli import run_lead_generation
from ai_utils import summarize_message
from storage import get_analytics_summary
from analytics_engine import analytics_engine
from lead_finder import find_leads, find_leads_bulk, validate_and_clean_urls
from analyzer import analyze_website
from creator import create_content
from bypass_output_handler import bypass_output_handler
from email_extractor import extract_emails_from_website, process_client_email


def _format_ui_message(event: Dict[str, Any]) -> Dict[str, str]:
    t = event.get('type')
    level = 'info'
    msg = ''
    if t == 'pipeline_start':
        inp = event.get('input') or {}
        msg = f"Started: {inp.get('url','')} (max_leads={inp.get('max_leads')})"
    elif t == 'my_site_analyzed':
        analysis = event.get('analysis') or {}
        msg = f"Analyzed your site • Industry: {analysis.get('industry','unknown')}"
    elif t == 'leads_found':
        urls = event.get('urls') or []
        msg = f"Found {len(urls)} leads"
    elif t == 'lead_start':
        msg = f"Processing {event.get('url','')}"
    elif t == 'lead_analyzed':
        a = event.get('analysis') or {}
        msg = f"Analyzed lead • Industry: {a.get('industry','unknown')}"
    elif t == 'lead_skipped':
        level = 'warn'
        msg = f"Skipped lead • {event.get('reason','unknown')}"
    elif t == 'lead_saved':
        status = event.get('status','success')
        level = 'info' if status == 'success' else 'warn'
        msg = f"Saved lead • {status}"
    elif t == 'lead_error':
        level = 'error'
        msg = f"Lead error • {event.get('error','')}"
    elif t == 'pipeline_complete':
        msg = f"Done • Success: {event.get('successful',0)}, Failed: {event.get('failed',0)}"
    elif t == 'server_error':
        level = 'error'
        msg = f"Server error • {event.get('error','')}"
    else:
        msg = t or 'event'
    # AI polish (best-effort)
    polished = summarize_message(msg, msg)
    return {'message': polished, 'level': level}


class EventBroker:
    def __init__(self) -> None:
        self.listeners = []
        self.lock = threading.Lock()

    def add_listener(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=1000)
        with self.lock:
            self.listeners.append(q)
        return q

    def remove_listener(self, q: queue.Queue) -> None:
        with self.lock:
            if q in self.listeners:
                self.listeners.remove(q)

    def publish(self, event: Dict[str, Any]) -> None:
        ui = _format_ui_message(event)
        data = {
            'ts': datetime.now(timezone.utc).isoformat(),
            **event,
            'ui': ui,
        }
        with self.lock:
            targets = list(self.listeners)
        for q in targets:
            try:
                q.put_nowait(data)
            except queue.Full:
                # Drop if overwhelmed
                pass


broker = EventBroker()
app = Flask(__name__)

# Beast Mode state tracking
beast_mode_active = False
beast_mode_stop_flag = False


@app.get('/favicon.ico')
def favicon():
    return Response(status=204)

INDEX_HTML = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>Lead Scan Dashboard</title>
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <style>
    * { box-sizing: border-box; }
    body {
      font-family: system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif;
      margin: 0;
      background: #f3f4f6;
      height: 100vh;
      overflow: hidden;
    }
    .app-bar {
      background: #0b5fff;
      color: #fff;
      padding: 14px 20px;
      font-weight: 600;
      font-size: 14px;
      box-shadow: 0 1px 3px rgba(0,0,0,0.1);
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .tabs {
      display: flex;
      gap: 8px;
    }
    .tab-btn {
      background: rgba(255,255,255,0.2);
      border: none;
      color: #fff;
      padding: 6px 12px;
      cursor: pointer;
      border-radius: 4px;
      font-size: 12px;
      transition: background 0.2s;
    }
    .tab-btn.active {
      background: #fff;
      color: #0b5fff;
      font-weight: 600;
    }
    .tab-btn:hover { background: rgba(255,255,255,0.3); }
    .tab-btn.active:hover { background: #fff; }
    .container {
      padding: 16px;
      display: grid;
      grid-template-columns: 1fr 1fr;
      grid-template-rows: auto auto;
      gap: 16px;
      height: calc(100vh - 54px);
      overflow: hidden;
    }
    .tab-content {
      display: none;
    }
    .tab-content.active {
      display: contents;
    }
    .panel {
      border: 1px solid #e5e7eb;
      border-radius: 8px;
      overflow: hidden;
      background: #fff;
      display: flex;
      flex-direction: column;
    }
    .panel h3 {
      margin: 0;
      padding: 14px 16px;
      background: #f9fafb;
      border-bottom: 1px solid #e5e7eb;
      font-size: 14px;
      font-weight: 600;
      color: #1f2937;
    }
    .panel .content {
      padding: 16px;
      flex: 1;
      overflow-y: auto;
      overflow-x: hidden;
      display: flex;
      flex-direction: column;
    }
    .form-row {
      display: grid;
      grid-template-columns: 80px 1fr;
      gap: 10px;
      align-items: flex-start;
      margin-bottom: 10px;
    }
    .form-row label {
      padding-top: 8px;
      font-size: 13px;
      color: #374151;
      font-weight: 500;
    }
    input[type=text], textarea, input[type=number] {
      width: 100%;
      padding: 8px;
      border: 1px solid #d1d5db;
      border-radius: 6px;
      font-size: 13px;
      font-family: inherit;
    }
    textarea {
      resize: vertical;
      min-height: 60px;
    }
    button {
      background: #0b5fff;
      color: #fff;
      border: 0;
      padding: 10px 16px;
      border-radius: 6px;
      font-weight: 600;
      cursor: pointer;
      font-size: 13px;
      transition: background 0.2s;
    }
    button:hover { background: #0a4fd9; }
    button:disabled { opacity: 0.6; cursor: not-allowed; }
    #status {
      margin-top: 10px;
      font-size: 12px;
      color: #374151;
      font-weight: 500;
    }
    .url-list-container {
      flex: 1;
      overflow: hidden;
      display: flex;
      flex-direction: column;
    }
    .list {
      list-style: none;
      padding: 0;
      margin: 0;
      flex: 1;
      overflow-y: auto;
      overflow-x: hidden;
    }
    .list li {
      border-bottom: 1px solid #f3f4f6;
      padding: 8px 0;
      font-size: 13px;
      color: #1f2937;
      word-break: break-all;
    }
    .list li:last-child { border-bottom: none; }
    .events-container {
      grid-column: 1 / -1;
      min-height: 400px;
    }
    .log-wrapper {
      flex: 1;
      overflow: hidden;
      display: flex;
      flex-direction: column;
    }
    .log {
      font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
      font-size: 11px;
      background: #0f172a;
      color: #94a3b8;
      padding: 12px;
      flex: 1;
      overflow: auto;
      border-radius: 4px;
      line-height: 1.4;
      white-space: pre-wrap;
      word-wrap: break-word;
    }
    .stats-grid {
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 16px;
      margin-bottom: 16px;
    }
    .stat-card {
      background: #f9fafb;
      padding: 16px;
      border-radius: 8px;
      border: 1px solid #e5e7eb;
    }
    .stat-card .value {
      font-size: 28px;
      font-weight: 700;
      color: #0b5fff;
      margin: 8px 0;
    }
    .stat-card .label {
      font-size: 12px;
      color: #6b7280;
      text-transform: uppercase;
      letter-spacing: 0.5px;
    }
    .industry-list {
      flex: 1;
      overflow-y: auto;
    }
    .industry-item {
      padding: 8px 0;
      border-bottom: 1px solid #f3f4f6;
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 16px;
      font-size: 13px;
    }
    .industry-item:last-child { border-bottom: none; }
    .industry-count {
      background: #0b5fff;
      color: #fff;
      padding: 2px 8px;
      border-radius: 12px;
      font-weight: 600;
      font-size: 12px;
    }
    .job-item {
      padding: 12px;
      background: #f9fafb;
      border: 1px solid #e5e7eb;
      border-radius: 6px;
      margin-bottom: 12px;
      font-size: 12px;
    }
    .job-item .job-title {
      font-weight: 600;
      color: #1f2937;
      margin-bottom: 4px;
    }
    .job-item .job-schedule {
      color: #6b7280;
      font-family: monospace;
    }
    .scheduler-controls {
      display: flex;
      gap: 8px;
      margin-bottom: 16px;
    }
    .scheduler-controls button {
      flex: 1;
    }
    .bypass-status-box {
      padding: 12px;
      border-radius: 6px;
      margin-bottom: 12px;
      font-size: 12px;
      font-weight: 500;
    }
    .bypass-status-success {
      background: #ecfdf5;
      border: 1px solid #6ee7b7;
      color: #065f46;
    }
    .bypass-status-warning {
      background: #fffbeb;
      border: 1px solid #fcd34d;
      color: #92400e;
    }
    .bypass-status-error {
      background: #fef2f2;
      border: 1px solid #fca5a5;
      color: #7f1d1d;
    }
    .bypass-status-pending {
      background: #eff6ff;
      border: 1px solid #93c5fd;
      color: #1e3a8a;
    }
    .iframe-container {
      border: 2px dashed #e5e7eb;
      border-radius: 8px;
      overflow: hidden;
      height: 600px;
      background: #f9fafb;
      display: flex;
      align-items: center;
      justify-content: center;
      margin-bottom: 12px;
    }
    .iframe-container iframe {
      width: 100%;
      height: 100%;
      border: none;
    }
    .iframe-loader {
      text-align: center;
      color: #6b7280;
    }
    .bypass-url-item {
      padding: 10px;
      background: #f9fafb;
      border: 1px solid #e5e7eb;
      border-radius: 6px;
      margin-bottom: 8px;
      font-size: 12px;
    }
    .bypass-url-item .url-text {
      color: #1f2937;
      font-weight: 500;
      margin-bottom: 4px;
      word-break: break-all;
    }
    .bypass-url-item .url-status {
      display: flex;
      gap: 8px;
      align-items: center;
    }
    .bypass-url-item .status-badge {
      padding: 2px 8px;
      border-radius: 4px;
      font-size: 11px;
      font-weight: 600;
    }
    .status-accessible {
      background: #dcfce7;
      color: #166534;
    }
    .status-blocked {
      background: #fee2e2;
      color: #991b1b;
    }
    .status-pending {
      background: #dbeafe;
      color: #1e40af;
    }
    .bypass-progress {
      display: flex;
      gap: 8px;
      align-items: center;
      margin-bottom: 12px;
    }
    .bypass-progress-bar {
      flex: 1;
      height: 6px;
      background: #e5e7eb;
      border-radius: 3px;
      overflow: hidden;
    }
    .bypass-progress-bar-fill {
      height: 100%;
      background: #0b5fff;
      transition: width 0.3s;
    }
    .bypass-progress-text {
      font-size: 12px;
      color: #6b7280;
      min-width: 80px;
      text-align: right;
    }
  </style>
</head>
<body>
  <div class="app-bar">
    <div>Lead Generation - Smart Assistant</div>
    <div class="tabs">
      <button class="tab-btn active" onclick="switchTab('scanner')">Scanner</button>
      <button class="tab-btn" style="background: linear-gradient(135deg, #ff6b6b, #ee5a6f); border: 1px solid #ff5555;" onclick="switchTab('beast')">🔥 Beast Mode</button>
      <button class="tab-btn" style="background: linear-gradient(135deg, #fbbf24, #f59e0b); border: 1px solid #f59e0b;" onclick="switchTab('bypass')">🔓 Bypass</button>
      <button class="tab-btn" onclick="switchTab('analytics')">Analytics</button>
      <button class="tab-btn" onclick="switchTab('advanced')">Advanced</button>
      <button class="tab-btn" onclick="switchTab('scheduler')">Scheduler</button>
    </div>
  </div>

  <div class="container">
    <div id="scanner-tab" class="tab-content active">
      <div class="panel">
        <h3>Start a Run</h3>
        <div class="content">
          <div class="form-row">
            <label>Website URL</label>
            <input id="url" type="text" placeholder="https://your-company.com" />
          </div>
          <div class="form-row">
            <label>Description</label>
            <textarea id="desc" placeholder="Describe your business and services..."></textarea>
          </div>
          <div class="form-row">
            <label>Max Leads</label>
            <input id="max" type="number" min="1" placeholder="Optional" />
          </div>
          <div class="form-row">
            <label>Industry</label>
            <input id="industry" type="text" placeholder="e.g., law firms" />
          </div>
          <button id="start">Start Scan</button>
          <div id="status"></div>
        </div>
      </div>

      <div class="panel">
        <h3>URLs Discovered</h3>
        <div class="content">
          <div class="url-list-container">
            <ul id="urlList" class="list"></ul>
          </div>
        </div>
      </div>

      <div class="panel events-container">
        <h3>Live Events</h3>
        <div class="content">
          <div class="log-wrapper">
            <pre id="log" class="log"></pre>
          </div>
        </div>
      </div>
    </div>

    <div id="beast-tab" class="tab-content">
      <div class="panel">
        <h3>🔥 Beast Mode - Bulk Scanning (Up to 250+ Leads)</h3>
        <div class="content">
          <div class="form-row">
            <label>Website URL</label>
            <input id="beast-url" type="text" placeholder="https://your-company.com" />
          </div>
          <div class="form-row">
            <label>Description</label>
            <textarea id="beast-desc" placeholder="Describe your business and services..."></textarea>
          </div>
          <div class="form-row">
            <label>Industry</label>
            <input id="beast-industry" type="text" placeholder="e.g., law firms" />
          </div>
          <div class="form-row">
            <label>Range (Scan Count)</label>
            <input id="beast-range" type="number" min="10" max="300" value="100" placeholder="How many websites to scan (10-300)" />
          </div>
          <div class="form-row">
            <label>Max Leads per Website</label>
            <input id="beast-max-leads" type="number" min="1" value="1" placeholder="Process this many from each" />
          </div>
          <div style="display: flex; gap: 8px;">
            <button id="beast-start" style="flex: 1; background: linear-gradient(135deg, #ff6b6b, #ee5a6f);">▶ Start Beast Mode</button>
            <button id="beast-stop" style="flex: 1; background: #6b7280; display: none;">⏹ Stop</button>
          </div>
          <div id="beast-status" style="margin-top: 10px; font-size: 12px; color: #374151;"></div>
        </div>
      </div>

      <div class="panel">
        <h3>Websites Scanned</h3>
        <div class="content">
          <div class="url-list-container">
            <ul id="beastUrlList" class="list"></ul>
          </div>
        </div>
      </div>

      <div class="panel events-container">
        <h3>Beast Mode Events</h3>
        <div class="content">
          <div class="log-wrapper">
            <pre id="beast-log" class="log"></pre>
          </div>
        </div>
      </div>
    </div>

    <div id="analytics-tab" class="tab-content">
      <div class="panel">
        <h3>Analytics Summary</h3>
        <div class="content">
          <div class="stats-grid">
            <div class="stat-card">
              <div class="label">Total Leads</div>
              <div class="value" id="totalLeads">0</div>
            </div>
            <div class="stat-card">
              <div class="label">Industries Found</div>
              <div class="value" id="industriesCount">0</div>
            </div>
          </div>
          <button onclick="loadAnalytics()" style="margin-bottom: 12px;">Refresh Analytics</button>
        </div>
      </div>

      <div class="panel">
        <h3>Leads by Industry</h3>
        <div class="content">
          <div class="industry-list" id="industryList">
            <p style="color: #6b7280; font-size: 13px;">Loading...</p>
          </div>
        </div>
      </div>
    </div>

    <div id="advanced-tab" class="tab-content">
      <div class="panel">
        <h3>Lead Quality Analysis</h3>
        <div class="content">
          <div id="qualityStats" style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 16px;">
            <div class="stat-card">
              <div class="label">Excellent (80+)</div>
              <div class="value" id="qualityExcellent">0</div>
            </div>
            <div class="stat-card">
              <div class="label">Good (60-79)</div>
              <div class="value" id="qualityGood">0</div>
            </div>
            <div class="stat-card">
              <div class="label">Fair (40-59)</div>
              <div class="value" id="qualityFair">0</div>
            </div>
            <div class="stat-card">
              <div class="label">Poor (0-39)</div>
              <div class="value" id="qualityPoor">0</div>
            </div>
          </div>
          <button onclick="loadAdvancedAnalytics()" style="width: 100%;">Refresh Advanced Analytics</button>
        </div>
      </div>

      <div class="panel">
        <h3>Conversion & ROI Metrics</h3>
        <div class="content">
          <div id="conversionMetrics" style="display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px;">
            <div class="stat-card">
              <div class="label">Conversion Rate</div>
              <div class="value" id="conversionRate">0%</div>
            </div>
            <div class="stat-card">
              <div class="label">Total ROI</div>
              <div class="value" id="roiValue">0%</div>
            </div>
            <div class="stat-card">
              <div class="label">Revenue Generated</div>
              <div class="value" id="totalRevenue">$0</div>
            </div>
            <div class="stat-card">
              <div class="label">Cost Per Conversion</div>
              <div class="value" id="costPerConversion">$0</div>
            </div>
          </div>
        </div>
      </div>

      <div class="panel">
        <h3>Email Engagement</h3>
        <div class="content">
          <div id="emailMetrics" style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px;">
            <div class="stat-card">
              <div class="label">Open Rate</div>
              <div class="value" id="openRate">0%</div>
            </div>
            <div class="stat-card">
              <div class="label">Click Rate</div>
              <div class="value" id="clickRate">0%</div>
            </div>
            <div class="stat-card">
              <div class="label">Total Opens</div>
              <div class="value" id="totalOpens">0</div>
            </div>
          </div>
        </div>
      </div>

      <div class="panel">
        <h3>Top Performing Industries</h3>
        <div class="content">
          <div id="industryPerformance" style="overflow-y: auto; height: 250px;">
            <p style="color: #6b7280;">Loading industry data...</p>
          </div>
        </div>
      </div>
    </div>

    <div id="scheduler-tab" class="tab-content">
      <div class="panel">
        <h3>Scheduler Control</h3>
        <div class="content">
          <div class="scheduler-controls">
            <button onclick="startScheduler()">Start Scheduler</button>
            <button onclick="stopScheduler()">Stop Scheduler</button>
            <button onclick="refreshSchedulerStatus()">Refresh</button>
          </div>
          <div id="schedulerStatus" style="font-size: 12px; color: #6b7280; padding: 12px; background: #f9fafb; border-radius: 6px;">
            Loading scheduler status...
          </div>
        </div>
      </div>

      <div class="panel events-container">
        <h3>Scheduled Jobs</h3>
        <div class="content">
          <div id="jobsList"></div>
        </div>
      </div>
    </div>

    <div id="bypass-tab" class="tab-content">
      <div class="panel">
        <h3>🔓 Bypass Scan - Cache & Protection Bypass</h3>
        <div class="content">
          <div class="form-row">
            <label>Website URL</label>
            <input id="bypass-url" type="text" placeholder="https://your-company.com" />
          </div>
          <div class="form-row">
            <label>Description</label>
            <textarea id="bypass-desc" placeholder="Describe your business and services..."></textarea>
          </div>
          <div class="form-row">
            <label>Industry</label>
            <input id="bypass-industry" type="text" placeholder="e.g., gaming, law firms" />
          </div>
          <div class="form-row">
            <label>Max Leads</label>
            <input id="bypass-max-leads" type="number" min="1" value="5" placeholder="Maximum leads to process" />
          </div>
          <div style="display: flex; gap: 8px;">
            <button id="bypass-start" style="flex: 1; background: linear-gradient(135deg, #fbbf24, #f59e0b);">▶ Start Bypass Scan</button>
            <button id="bypass-stop" style="flex: 1; background: #6b7280; display: none;">⏹ Stop</button>
          </div>
          <div id="bypass-status" style="margin-top: 10px; font-size: 12px; color: #374151;"></div>
        </div>
      </div>

      <div class="panel">
        <h3>Bypass Progress</h3>
        <div class="content">
          <div id="bypass-progress-container"></div>
          <div id="bypass-urls-list" style="flex: 1; overflow-y: auto;"></div>
        </div>
      </div>

      <div class="panel">
        <h3>Manual Cache Bypass</h3>
        <div class="content">
          <div id="bypass-iframe-container" style="display: none;">
            <p style="color: #6b7280; font-size: 12px; margin-bottom: 12px;">
              ⚠️ Website requires manual cache clearing. Please clear browser cache/cookies and click "Continue" when ready.
            </p>
            <div class="iframe-container">
              <iframe id="bypass-iframe" src="about:blank"></iframe>
            </div>
            <div style="display: flex; gap: 8px;">
              <button onclick="bypassContinueAfterManualClear()" style="flex: 1;">✓ Cache Cleared - Continue</button>
              <button onclick="bypassSkipURL()" style="flex: 1; background: #6b7280;">⊘ Skip This URL</button>
            </div>
          </div>
          <div id="bypass-no-iframe-message" style="text-align: center; color: #6b7280; padding: 20px;">
            <p>No URL requires manual bypass at this moment.</p>
          </div>
        </div>
      </div>

      <div class="panel events-container">
        <h3>Bypass Events</h3>
        <div class="content">
          <div class="log-wrapper">
            <pre id="bypass-log" class="log"></pre>
          </div>
        </div>
      </div>
    </div>
  </div>

  <script src="/static/dashboard.js"></script>
  <script>
    function switchTab(tabName) {
      document.querySelectorAll('.tab-content').forEach(el => el.classList.remove('active'));
      document.querySelectorAll('.tab-btn').forEach(el => el.classList.remove('active'));
      document.getElementById(tabName + '-tab').classList.add('active');
      event.target.classList.add('active');

      if (tabName === 'analytics') {
        loadAnalytics();
      } else if (tabName === 'advanced') {
        loadAdvancedAnalytics();
      } else if (tabName === 'scheduler') {
        refreshSchedulerStatus();
      }
    }

    function loadAnalytics() {
      fetch('/analytics/summary')
        .then(r => r.json())
        .then(data => {
          document.getElementById('totalLeads').textContent = data.total_leads || 0;
          const industryData = data.leads_by_industry || {};
          const count = Object.keys(industryData).length;
          document.getElementById('industriesCount').textContent = count;

          const listHtml = Object.entries(industryData)
            .sort((a, b) => b[1] - a[1])
            .map(([ind, count]) => `
              <div class="industry-item">
                <span>${ind || 'Unknown'}</span>
                <span class="industry-count">${count}</span>
              </div>
            `)
            .join('');
          document.getElementById('industryList').innerHTML = listHtml || '<p style="color: #6b7280;">No data yet</p>';
        })
        .catch(e => console.error('Analytics error:', e));
    }

    function startScheduler() {
      fetch('/scheduler/start', {method: 'POST'})
        .then(r => r.json())
        .then(data => {
          alert(data.ok ? 'Scheduler started' : 'Error: ' + (data.error || 'Unknown'));
          refreshSchedulerStatus();
        });
    }

    function stopScheduler() {
      fetch('/scheduler/stop', {method: 'POST'})
        .then(r => r.json())
        .then(data => {
          alert(data.ok ? 'Scheduler stopped' : 'Error: ' + (data.error || 'Unknown'));
          refreshSchedulerStatus();
        });
    }

    function refreshSchedulerStatus() {
      fetch('/scheduler/status')
        .then(r => r.json())
        .then(data => {
          const status = `Running: ${data.running ? 'Yes' : 'No'} | Jobs: ${data.total_jobs || 0}`;
          document.getElementById('schedulerStatus').innerHTML = status;

          const jobsHtml = (data.jobs || [])
            .map(job => `
              <div class="job-item">
                <div class="job-title">${job.id}</div>
                <div class="job-schedule">Schedule: ${job.schedule}</div>
                <div style="color: #0b5fff; font-size: 11px;">Next: ${job.next_run_time || 'N/A'}</div>
              </div>
            `)
            .join('');
          document.getElementById('jobsList').innerHTML = jobsHtml || '<p style="color: #6b7280; font-size: 13px;">No scheduled jobs</p>';
        })
        .catch(e => console.error('Scheduler error:', e));
    }

    function loadAdvancedAnalytics() {
      Promise.all([
        fetch('/advanced-analytics/quality').then(r => r.json()),
        fetch('/advanced-analytics/conversions').then(r => r.json()),
        fetch('/advanced-analytics/email-engagement').then(r => r.json()),
        fetch('/advanced-analytics/industry-performance').then(r => r.json()),
        fetch('/advanced-analytics/roi').then(r => r.json())
      ])
      .then(([quality, conversions, email, industries, roi]) => {
        document.getElementById('qualityExcellent').textContent = quality.excellent || 0;
        document.getElementById('qualityGood').textContent = quality.good || 0;
        document.getElementById('qualityFair').textContent = quality.fair || 0;
        document.getElementById('qualityPoor').textContent = quality.poor || 0;

        document.getElementById('conversionRate').textContent = (conversions.conversion_rate || 0) + '%';
        document.getElementById('roiValue').textContent = (roi.roi || 0) + '%';
        document.getElementById('totalRevenue').textContent = '$' + (conversions.total_value || 0).toLocaleString();
        document.getElementById('costPerConversion').textContent = '$' + (roi.cost_per_conversion || 0).toFixed(2);

        document.getElementById('openRate').textContent = (email.open_rate || 0) + '%';
        document.getElementById('clickRate').textContent = (email.click_rate || 0) + '%';
        document.getElementById('totalOpens').textContent = email.total_opens || 0;

        const industryHtml = Object.entries(industries || {})
          .sort((a, b) => (b[1].conversion_rate || 0) - (a[1].conversion_rate || 0))
          .map(([industry, data]) => `
            <div style="padding: 10px; border-bottom: 1px solid #f3f4f6; font-size: 12px;">
              <div style="font-weight: 600; color: #1f2937; margin-bottom: 4px;">${industry}</div>
              <div style="color: #6b7280;">
                Leads: ${data.total_leads} | Conversion: ${(data.conversion_rate || 0).toFixed(1)}% | Avg Quality: ${(data.avg_quality || 0).toFixed(1)}
              </div>
            </div>
          `)
          .join('');
        document.getElementById('industryPerformance').innerHTML = industryHtml || '<p style="color: #6b7280; font-size: 12px; padding: 10px;">No industry data</p>';
      })
      .catch(e => console.error('Advanced analytics error:', e));
    }

    let bypassMode = {
      active: false,
      currentURL: null,
      urlIndex: 0,
      urls: [],
      results: {},
      eventSource: null
    };

    function startBypassScan() {
      const url = document.getElementById('bypass-url').value.trim();
      const description = document.getElementById('bypass-desc').value.trim();
      const industry = document.getElementById('bypass-industry').value.trim();
      const maxLeads = parseInt(document.getElementById('bypass-max-leads').value) || 5;

      if (!url || !description || !industry) {
        alert('Please fill in Website URL, Description, and Industry');
        return;
      }

      bypassMode.active = true;
      document.getElementById('bypass-start').style.display = 'none';
      document.getElementById('bypass-stop').style.display = 'block';
      document.getElementById('bypass-status').innerHTML = '<div class="bypass-status-box bypass-status-pending">Starting bypass scan...</div>';

      const payload = {
        url: url,
        description: description,
        industry: industry,
        max_leads: maxLeads
      };

      fetch('/start-bypass-scan', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      })
      .then(r => r.json())
      .then(data => {
        if (data.ok) {
          connectBypassEventStream();
        } else {
          alert('Error: ' + (data.error || 'Unknown'));
          bypassMode.active = false;
          document.getElementById('bypass-start').style.display = 'block';
          document.getElementById('bypass-stop').style.display = 'none';
        }
      })
      .catch(e => {
        console.error('Start error:', e);
        alert('Error starting bypass scan');
        bypassMode.active = false;
        document.getElementById('bypass-start').style.display = 'block';
        document.getElementById('bypass-stop').style.display = 'none';
      });
    }

    function connectBypassEventStream() {
      if (bypassMode.eventSource) {
        bypassMode.eventSource.close();
      }

      bypassMode.eventSource = new EventSource('/events');
      bypassMode.eventSource.onmessage = (e) => {
        const event = JSON.parse(e.data);
        handleBypassEvent(event);
      };
      bypassMode.eventSource.onerror = () => {
        console.error('Event stream error');
        if (bypassMode.eventSource) {
          bypassMode.eventSource.close();
        }
      };
    }

    function handleBypassEvent(event) {
      if (!bypassMode.active) return;

      const type = event.type;
      const log = document.getElementById('bypass-log');

      log.textContent += `[${new Date().toLocaleTimeString()}] ${JSON.stringify({type, message: event.ui?.message || type})}\n`;
      log.scrollTop = log.scrollHeight;

      if (type === 'bypass_url_check_started') {
        bypassMode.currentURL = event.url;
        bypassMode.urlIndex = event.index || 0;
        addBypassURLItem(event.url, 'pending', 'Checking...');
      } else if (type === 'bypass_url_accessible') {
        bypassMode.results[event.url] = { success: true, method: 'direct' };
        updateBypassURLItem(event.url, 'accessible', '✓ Direct Access');
      } else if (type === 'bypass_url_blocked') {
        bypassMode.results[event.url] = { blocked: true };
        updateBypassURLItem(event.url, 'blocked', '⚠ Cache Detected');
        showManualBypassIframe(event.url);
      } else if (type === 'bypass_url_bypassed') {
        bypassMode.results[event.url] = { success: true, method: event.method || 'scraperapi' };
        updateBypassURLItem(event.url, 'accessible', `✓ Bypassed (${event.method})`);
      } else if (type === 'bypass_url_error') {
        bypassMode.results[event.url] = { error: event.error };
        updateBypassURLItem(event.url, 'blocked', '✗ Error: ' + event.error);
      } else if (type === 'bypass_complete') {
        document.getElementById('bypass-status').innerHTML =
          `<div class="bypass-status-box bypass-status-success">✓ Bypass scan complete! Successful: ${event.successful}, Failed: ${event.failed}</div>`;
        bypassMode.active = false;
        document.getElementById('bypass-start').style.display = 'block';
        document.getElementById('bypass-stop').style.display = 'none';
      } else if (type === 'bypass_stopped') {
        document.getElementById('bypass-status').innerHTML =
          `<div class="bypass-status-box bypass-status-warning">⊘ Bypass scan stopped</div>`;
        bypassMode.active = false;
        document.getElementById('bypass-start').style.display = 'block';
        document.getElementById('bypass-stop').style.display = 'none';
      } else if (type === 'bypass_error') {
        document.getElementById('bypass-status').innerHTML =
          `<div class="bypass-status-box bypass-status-error">✗ Error: ${event.error}</div>`;
        bypassMode.active = false;
        document.getElementById('bypass-start').style.display = 'block';
        document.getElementById('bypass-stop').style.display = 'none';
      }
    }

    function addBypassURLItem(url, status, statusText) {
      const list = document.getElementById('bypass-urls-list');
      const item = document.createElement('div');
      item.className = 'bypass-url-item';
      item.id = 'bypass-item-' + btoa(url);
      item.innerHTML = `
        <div class="url-text">${url}</div>
        <div class="url-status">
          <span class="status-badge status-${status}">${statusText}</span>
        </div>
      `;
      list.appendChild(item);
    }

    function updateBypassURLItem(url, status, statusText) {
      const item = document.getElementById('bypass-item-' + btoa(url));
      if (item) {
        item.querySelector('.status-badge').className = `status-badge status-${status}`;
        item.querySelector('.status-badge').textContent = statusText;
      }
    }

    function showManualBypassIframe(url) {
      document.getElementById('bypass-no-iframe-message').style.display = 'none';
      document.getElementById('bypass-iframe-container').style.display = 'block';
      document.getElementById('bypass-iframe').src = url;
    }

    function bypassContinueAfterManualClear() {
      const url = bypassMode.currentURL;
      if (!url) return;

      fetch('/bypass-url-manual-cleared', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: url })
      })
      .then(r => r.json())
      .then(data => {
        document.getElementById('bypass-iframe-container').style.display = 'none';
        document.getElementById('bypass-no-iframe-message').style.display = 'block';
        if (data.ok) {
          updateBypassURLItem(url, 'accessible', '✓ Manual Bypass OK');
          bypassMode.results[url] = { success: true, method: 'manual' };
        }
      })
      .catch(e => console.error('Continue error:', e));
    }

    function bypassSkipURL() {
      const url = bypassMode.currentURL;
      if (!url) return;

      document.getElementById('bypass-iframe-container').style.display = 'none';
      document.getElementById('bypass-no-iframe-message').style.display = 'block';
      updateBypassURLItem(url, 'blocked', '⊘ Skipped');
      bypassMode.results[url] = { skipped: true };

      fetch('/bypass-url-skipped', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: url })
      })
      .catch(e => console.error('Skip error:', e));
    }

    function stopBypassScan() {
      fetch('/stop-bypass-scan', { method: 'POST' })
        .then(r => r.json())
        .then(data => {
          if (data.ok) {
            bypassMode.active = false;
            document.getElementById('bypass-start').style.display = 'block';
            document.getElementById('bypass-stop').style.display = 'none';
          }
        });
    }

    document.getElementById('bypass-start').onclick = startBypassScan;
    document.getElementById('bypass-stop').onclick = stopBypassScan;
  </script>
</body>
</html>
"""


@app.get('/')
def index():
    return render_template_string(INDEX_HTML)


@app.get('/events')
def events():
    q = broker.add_listener()

    def gen():
        try:
            while True:
                try:
                    item = q.get(timeout=60)
                except queue.Empty:
                    item = {'type': 'keepalive', 'ts': datetime.now(timezone.utc).isoformat()}
                yield f"data: {json.dumps(item)}\n\n"
        finally:
            broker.remove_listener(q)

    return Response(gen(), mimetype='text/event-stream')


def run_beast_mode(my_url: str, my_description: str, target_industry: str, scan_range: int, max_leads_per_site: int):
    """Run Beast Mode bulk scanning"""
    global beast_mode_active, beast_mode_stop_flag

    try:
        beast_mode_active = True
        beast_mode_stop_flag = False

        broker.publish({
            'type': 'beast_start',
            'industry': target_industry,
            'range': scan_range,
            'ui': {'message': f'Beast Mode: Finding up to {scan_range} websites in {target_industry}...'}
        })

        my_business_name = my_url.replace('https://', '').replace('http://', '').split('/')[0]
        my_summary = f"{my_description}\n\nBusiness: {my_business_name}"

        broker.publish({
            'type': 'beast_analyzing_my_site',
            'ui': {'message': 'Analyzing your website...'}
        })

        my_business_data = analyze_website(my_url, user_description=my_description)
        if not my_business_data:
            my_business_data = {'summary': my_description, 'industry': target_industry}

        broker.publish({
            'type': 'beast_finding_leads',
            'ui': {'message': f'Finding {scan_range} websites in {target_industry}...'}
        })

        client_urls = find_leads_bulk(target_industry, num_results=scan_range)

        if not client_urls:
            broker.publish({
                'type': 'beast_complete',
                'total': 0,
                'successful': 0,
                'failed': 0,
                'ui': {'message': 'Beast Mode: No leads found'}
            })
            beast_mode_active = False
            return

        client_urls = validate_and_clean_urls(client_urls)

        broker.publish({
            'type': 'beast_leads_found',
            'count': len(client_urls),
            'ui': {'message': f'Beast Mode: Found {len(client_urls)} websites. Processing...'}
        })

        successful = 0
        failed = 0

        for idx, client_url in enumerate(client_urls, 1):
            if beast_mode_stop_flag:
                broker.publish({
                    'type': 'beast_stopped',
                    'ui': {'message': 'Beast Mode: Stopped by user'}
                })
                break

            try:
                broker.publish({
                    'type': 'beast_lead_processing',
                    'index': idx,
                    'total': len(client_urls),
                    'url': client_url,
                    'ui': {'message': f'Beast Mode [{idx}/{len(client_urls)}]: Processing {client_url}...'}
                })

                client_data = analyze_website(client_url)

                if client_data and client_data.get('summary') != 'Unable to extract sufficient content':
                    client_summary = client_data.get('summary', '')
                    client_industry = client_data.get('industry', target_industry)

                    broker.publish({
                        'type': 'beast_generating_content',
                        'url': client_url,
                        'ui': {'message': f'Beast Mode: Generating email & PDF for {client_url}...'}
                    })

                    content = create_content(my_summary, client_summary, client_industry, client_url.replace('https://', '').split('/')[0])

                    if content.get('pdf_filepath'):
                        broker.publish({
                            'type': 'beast_lead_found',
                            'url': client_url,
                            'industry': client_industry,
                            'ui': {'message': f'Beast Mode: ✓ Success for {client_url}'}
                        })
                        successful += 1
                    else:
                        failed += 1
                else:
                    failed += 1

            except Exception as e:
                broker.publish({
                    'type': 'beast_lead_error',
                    'url': client_url,
                    'error': str(e),
                    'ui': {'message': f'Beast Mode: ✗ Error for {client_url}: {str(e)[:50]}'}
                })
                failed += 1

        broker.publish({
            'type': 'beast_complete',
            'total': len(client_urls),
            'successful': successful,
            'failed': failed,
            'ui': {'message': f'Beast Mode Complete: {successful}/{len(client_urls)} successful'}
        })

    except Exception as e:
        broker.publish({
            'type': 'beast_error',
            'error': str(e),
            'ui': {'message': f'Beast Mode Error: {str(e)}'}
        })
    finally:
        beast_mode_active = False


@app.post('/start-beast-mode')
def start_beast_mode():
    global beast_mode_active, beast_mode_stop_flag

    if beast_mode_active:
        return jsonify({'ok': False, 'error': 'Beast Mode is already running'}), 400

    data = request.get_json(force=True, silent=True) or {}
    url = data.get('url')
    description = data.get('description')
    industry = data.get('industry')
    scan_range = data.get('range', 100)
    max_leads = data.get('max_leads', 1)

    if not url or not description or not industry:
        return jsonify({'ok': False, 'error': 'url, description, and industry are required'}), 400

    if scan_range < 10 or scan_range > 300:
        return jsonify({'ok': False, 'error': 'range must be between 10 and 300'}), 400

    def worker():
        try:
            run_beast_mode(url, description, industry, scan_range, max_leads)
        except Exception as e:
            broker.publish({'type': 'beast_error', 'error': str(e)})

    beast_mode_stop_flag = False
    threading.Thread(target=worker, daemon=True).start()
    return jsonify({'ok': True, 'range': scan_range, 'industry': industry})


@app.post('/stop-beast-mode')
def stop_beast_mode():
    global beast_mode_stop_flag

    beast_mode_stop_flag = True
    return jsonify({'ok': True, 'message': 'Beast Mode will stop after current website'})


bypass_mode_active = False
bypass_mode_stop_flag = False


def run_bypass_scan(my_url: str, my_description: str, target_industry: str, max_leads: int):
    """Run Bypass mode - intelligent cache bypassing with output saving"""
    global bypass_mode_active, bypass_mode_stop_flag

    try:
        bypass_mode_active = True
        bypass_mode_stop_flag = False

        from bypass_scraper import bypass_scraper

        broker.publish({
            'type': 'bypass_start',
            'industry': target_industry,
            'ui': {'message': f'Bypass Mode: Finding {max_leads} leads in {target_industry}...'}
        })

        my_business_name = my_url.replace('https://', '').replace('http://', '').split('/')[0]

        broker.publish({
            'type': 'bypass_analyzing_my_site',
            'ui': {'message': 'Analyzing your website...'}
        })

        my_business_data = analyze_website(my_url, user_description=my_description)
        if not my_business_data:
            my_business_data = {'summary': my_description, 'industry': target_industry}

        broker.publish({
            'type': 'bypass_finding_leads',
            'ui': {'message': f'Finding {max_leads} leads in {target_industry}...'}
        })

        client_urls = find_leads(target_industry, num_results=max_leads)

        if not client_urls:
            broker.publish({
                'type': 'bypass_complete',
                'total': 0,
                'successful': 0,
                'failed': 0,
                'ui': {'message': 'Bypass Mode: No leads found'}
            })
            bypass_mode_active = False
            return

        client_urls = validate_and_clean_urls(client_urls)

        broker.publish({
            'type': 'bypass_leads_found',
            'count': len(client_urls),
            'ui': {'message': f'Bypass Mode: Found {len(client_urls)} websites. Processing with bypass logic...'}
        })

        successful = 0
        failed = 0
        session_urls_processed = []

        for idx, client_url in enumerate(client_urls, 1):
            if bypass_mode_stop_flag:
                broker.publish({
                    'type': 'bypass_stopped',
                    'ui': {'message': 'Bypass Mode: Stopped by user'}
                })
                break

            try:
                broker.publish({
                    'type': 'bypass_url_check_started',
                    'index': idx,
                    'total': len(client_urls),
                    'url': client_url,
                    'ui': {'message': f'Bypass [{idx}/{len(client_urls)}]: Checking {client_url}...'}
                })

                fetch_result = bypass_scraper.fetch_url_with_bypass(client_url)

                if fetch_result['success']:
                    if fetch_result['method'] == 'direct_https':
                        broker.publish({
                            'type': 'bypass_url_accessible',
                            'url': client_url,
                            'method': 'direct',
                            'ui': {'message': f'Bypass: ✓ {client_url} accessible via HTTPS'}
                        })
                    else:
                        broker.publish({
                            'type': 'bypass_url_bypassed',
                            'url': client_url,
                            'method': fetch_result['method'],
                            'ui': {'message': f'Bypass: ✓ {client_url} bypassed via {fetch_result["method"]}'}
                        })

                    client_data = analyze_website(client_url, user_description=my_description)
                    client_industry = (client_data or {}).get('industry', target_industry)
                    client_name = client_url.replace('https://', '').replace('http://', '').split('/')[0]

                    broker.publish({
                        'type': 'bypass_generating_content',
                        'url': client_url,
                        'ui': {'message': f'Bypass: Generating email & PDF for {client_url}...'}
                    })

                    content = create_content(
                        my_description,
                        (client_data or {}).get('summary', ''),
                        client_industry,
                        client_name
                    )

                    if content.get('pdf_filepath'):
                        broker.publish({
                            'type': 'bypass_generating_content',
                            'url': client_url,
                            'ui': {'message': f'Bypass: Extracting emails from {client_url}...'}
                        })

                        extracted_emails = extract_emails_from_website(client_url)

                        broker.publish({
                            'type': 'bypass_generating_content',
                            'url': client_url,
                            'ui': {'message': f'Bypass: Saving results to business/output/bypass for {client_url}...'}
                        })

                        result_data = {
                            'client_name': client_name,
                            'client_industry': client_industry,
                            'email_draft': content.get('email_draft', ''),
                            'pdf_filepath': content.get('pdf_filepath', ''),
                            'extracted_emails': extracted_emails,
                            'analysis': {
                                'summary': client_data.get('summary', ''),
                                'industry': client_industry,
                                'extracted_text': client_data.get('extracted_text', '')
                            }
                        }

                        bypass_output_handler.save_bypass_result(client_url, result_data)

                        broker.publish({
                            'type': 'bypass_lead_found',
                            'url': client_url,
                            'industry': client_industry,
                            'ui': {'message': f'Bypass: ✓ Success for {client_url}'}
                        })
                        successful += 1
                        session_urls_processed.append(client_url)
                    else:
                        failed += 1

                elif fetch_result['needs_manual_bypass']:
                    broker.publish({
                        'type': 'bypass_url_blocked',
                        'url': client_url,
                        'ui': {'message': f'Bypass: ⚠ {client_url} needs manual cache clearing'}
                    })

                    is_accessible, _ = bypass_scraper.poll_accessibility(client_url, max_attempts=60, interval=5)

                    if is_accessible:
                        broker.publish({
                            'type': 'bypass_url_manual_cleared',
                            'url': client_url,
                            'ui': {'message': f'Bypass: ✓ {client_url} now accessible after manual clear'}
                        })

                        client_data = analyze_website(client_url, user_description=my_description)
                        client_industry = (client_data or {}).get('industry', target_industry)
                        client_name = client_url.replace('https://', '').replace('http://', '').split('/')[0]

                        content = create_content(
                            my_description,
                            (client_data or {}).get('summary', ''),
                            client_industry,
                            client_name
                        )

                        if content.get('pdf_filepath'):
                            extracted_emails = extract_emails_from_website(client_url)

                            result_data = {
                                'client_name': client_name,
                                'client_industry': client_industry,
                                'email_draft': content.get('email_draft', ''),
                                'pdf_filepath': content.get('pdf_filepath', ''),
                                'extracted_emails': extracted_emails,
                                'analysis': {
                                    'summary': client_data.get('summary', ''),
                                    'industry': client_industry,
                                    'extracted_text': client_data.get('extracted_text', '')
                                }
                            }

                            bypass_output_handler.save_bypass_result(client_url, result_data)

                            broker.publish({
                                'type': 'bypass_lead_found',
                                'url': client_url,
                                'ui': {'message': f'Bypass: ✓ Success for {client_url}'}
                            })
                            successful += 1
                            session_urls_processed.append(client_url)
                        else:
                            failed += 1
                    else:
                        broker.publish({
                            'type': 'bypass_url_error',
                            'url': client_url,
                            'error': 'Manual bypass timeout',
                            'ui': {'message': f'Bypass: ✗ {client_url} timeout'}
                        })
                        failed += 1

                else:
                    broker.publish({
                        'type': 'bypass_url_error',
                        'url': client_url,
                        'error': fetch_result.get('message', 'Unknown error'),
                        'ui': {'message': f'Bypass: ✗ Error for {client_url}'}
                    })
                    failed += 1

            except Exception as e:
                broker.publish({
                    'type': 'bypass_url_error',
                    'url': client_url,
                    'error': str(e),
                    'ui': {'message': f'Bypass: ✗ Error for {client_url}: {str(e)[:50]}'}
                })
                failed += 1

        bypass_output_handler.save_bypass_session_summary({
            'total_urls': len(client_urls),
            'successful': successful,
            'failed': failed,
            'urls_processed': session_urls_processed,
            'industry': target_industry,
            'my_url': my_url
        })

        broker.publish({
            'type': 'bypass_complete',
            'total': len(client_urls),
            'successful': successful,
            'failed': failed,
            'ui': {'message': f'Bypass Mode Complete: {successful}/{len(client_urls)} successful - Results saved to business/output/bypass'}
        })

    except Exception as e:
        broker.publish({
            'type': 'bypass_error',
            'error': str(e),
            'ui': {'message': f'Bypass Error: {str(e)}'}
        })
    finally:
        bypass_mode_active = False


@app.post('/start-bypass-scan')
def start_bypass_scan():
    global bypass_mode_active, bypass_mode_stop_flag

    if bypass_mode_active:
        return jsonify({'ok': False, 'error': 'Bypass Mode is already running'}), 400

    data = request.get_json(force=True, silent=True) or {}
    url = data.get('url')
    description = data.get('description')
    industry = data.get('industry')
    max_leads = data.get('max_leads', 5)

    if not url or not description or not industry:
        return jsonify({'ok': False, 'error': 'url, description, and industry are required'}), 400

    if max_leads < 1 or max_leads > 100:
        return jsonify({'ok': False, 'error': 'max_leads must be between 1 and 100'}), 400

    def worker():
        try:
            run_bypass_scan(url, description, industry, max_leads)
        except Exception as e:
            broker.publish({'type': 'bypass_error', 'error': str(e)})

    bypass_mode_stop_flag = False
    threading.Thread(target=worker, daemon=True).start()
    return jsonify({'ok': True, 'industry': industry, 'max_leads': max_leads})


@app.post('/stop-bypass-scan')
def stop_bypass_scan():
    global bypass_mode_stop_flag

    bypass_mode_stop_flag = True
    return jsonify({'ok': True, 'message': 'Bypass Mode will stop after current URL'})


@app.post('/bypass-url-manual-cleared')
def bypass_url_manual_cleared():
    data = request.get_json(force=True, silent=True) or {}
    url = data.get('url')

    if not url:
        return jsonify({'ok': False, 'error': 'url is required'}), 400

    broker.publish({
        'type': 'bypass_url_manual_cleared',
        'url': url,
        'ui': {'message': f'User cleared cache for {url}, continuing...'}
    })

    return jsonify({'ok': True})


@app.post('/bypass-url-skipped')
def bypass_url_skipped():
    data = request.get_json(force=True, silent=True) or {}
    url = data.get('url')

    if not url:
        return jsonify({'ok': False, 'error': 'url is required'}), 400

    broker.publish({
        'type': 'bypass_url_skipped',
        'url': url,
        'ui': {'message': f'User skipped {url}'}
    })

    return jsonify({'ok': True})


@app.post('/start')
def start_run():
    data = request.get_json(force=True, silent=True) or {}
    url = data.get('url')
    description = data.get('description')
    max_leads = data.get('max_leads')
    industry = data.get('industry')

    if not url or not description:
        return jsonify({'ok': False, 'error': 'url and description are required'}), 400

    def worker():
        try:
            run_lead_generation(description=description, url=url, max_leads=max_leads, event_sink=broker.publish, forced_industry=industry)
        except Exception as e:
            broker.publish({'type': 'server_error', 'error': str(e)})

    threading.Thread(target=worker, daemon=True).start()
    broker.publish({'type': 'run_queued', 'url': url, 'description': description, 'max_leads': max_leads})
    return jsonify({'ok': True})


@app.get('/analytics')
def get_analytics():
    """Get analytics summary from Google Sheets"""
    try:
        analytics = get_analytics_summary()
        return jsonify(analytics)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.get('/analytics/summary')
def get_analytics_summary_endpoint():
    """Get detailed analytics summary"""
    try:
        analytics = get_analytics_summary()
        return jsonify({
            'total_leads': analytics.get('total_leads', 0),
            'leads_by_industry': analytics.get('leads_by_industry', {}),
            'timestamp': datetime.now(timezone.utc).isoformat()
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.get('/scheduler/status')
def scheduler_status():
    """Get scheduler status"""
    try:
        from scheduler import scheduler_instance
        status = scheduler_instance.get_status()
        return jsonify(status)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.post('/scheduler/job')
def create_scheduler_job():
    """Create a new scheduled job"""
    try:
        from scheduler import scheduler_instance
        data = request.get_json(force=True, silent=True) or {}

        success = scheduler_instance.add_scheduled_job(
            job_id=data.get('job_id'),
            description=data.get('description'),
            business_url=data.get('business_url'),
            business_description=data.get('business_description'),
            schedule_cron=data.get('schedule_cron', '0 9 * * MON'),
            max_leads=data.get('max_leads')
        )

        if success:
            return jsonify({'ok': True, 'message': 'Job created successfully'})
        else:
            return jsonify({'ok': False, 'error': 'Failed to create job'}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.delete('/scheduler/job/<job_id>')
def delete_scheduler_job(job_id):
    """Delete a scheduled job"""
    try:
        from scheduler import scheduler_instance
        success = scheduler_instance.remove_scheduled_job(job_id)
        if success:
            return jsonify({'ok': True, 'message': 'Job deleted successfully'})
        else:
            return jsonify({'ok': False, 'error': 'Job not found'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.post('/scheduler/start')
def start_scheduler():
    """Start the scheduler"""
    try:
        from scheduler import scheduler_instance
        success = scheduler_instance.start()
        if success:
            return jsonify({'ok': True, 'message': 'Scheduler started'})
        else:
            return jsonify({'ok': False, 'error': 'Failed to start scheduler'}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.post('/scheduler/stop')
def stop_scheduler():
    """Stop the scheduler"""
    try:
        from scheduler import scheduler_instance
        success = scheduler_instance.stop()
        if success:
            return jsonify({'ok': True, 'message': 'Scheduler stopped'})
        else:
            return jsonify({'ok': False, 'error': 'Failed to stop scheduler'}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.get('/advanced-analytics/comprehensive')
def get_comprehensive_analytics():
    """Get comprehensive analytics report"""
    try:
        report = analytics_engine.get_comprehensive_report()
        return jsonify(report)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.get('/advanced-analytics/quality')
def get_quality_analytics():
    """Get lead quality distribution"""
    try:
        distribution = analytics_engine.get_lead_quality_distribution()
        return jsonify(distribution)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.get('/advanced-analytics/industry-performance')
def get_industry_performance():
    """Get performance metrics by industry"""
    try:
        performance = analytics_engine.get_industry_performance()
        return jsonify(performance)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.get('/advanced-analytics/conversions')
def get_conversion_analytics():
    """Get conversion metrics"""
    try:
        conversions = analytics_engine.get_conversion_metrics()
        return jsonify(conversions)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.get('/advanced-analytics/email-engagement')
def get_email_engagement_analytics():
    """Get email engagement metrics"""
    try:
        engagement = analytics_engine.get_email_engagement_metrics()
        return jsonify(engagement)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.get('/advanced-analytics/roi')
def get_roi_analytics():
    """Get ROI analysis"""
    try:
        roi = analytics_engine.get_roi_analysis()
        return jsonify(roi)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.get('/advanced-analytics/run-performance')
def get_runs_analytics():
    """Get run performance metrics"""
    try:
        performance = analytics_engine.get_run_performance()
        return jsonify(performance)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.get('/advanced-analytics/high-quality-leads')
def get_high_quality_leads():
    """Get all high-quality leads (75+ score)"""
    try:
        leads = analytics_engine.get_high_quality_leads(min_score=75.0)
        return jsonify({'leads': leads, 'total': len(leads)})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.get('/advanced-analytics/at-risk-leads')
def get_at_risk_leads():
    """Get leads with low engagement"""
    try:
        leads = analytics_engine.get_at_risk_leads()
        return jsonify({'leads': leads, 'total': len(leads)})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.post('/advanced-analytics/export-csv')
def export_analytics_csv():
    """Export analytics to CSV"""
    try:
        filepath = 'analytics_export_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S') + '.csv'
        success = analytics_engine.export_to_csv(filepath)
        if success:
            return jsonify({'ok': True, 'file': filepath, 'message': 'Analytics exported to CSV'})
        else:
            return jsonify({'ok': False, 'error': 'Failed to export'}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500


def main():
    parser = argparse.ArgumentParser(description='Lead Scanner Web UI')
    parser.add_argument('--port', type=int, default=5000, help='Port to run the web UI on')
    parser.add_argument('--auto-open', action='store_true', help='Open browser automatically')
    parser.add_argument('--url', type=str, help='If provided with --description, starts an immediate run')
    parser.add_argument('--description', type=str, help='Business description for immediate run')
    parser.add_argument('--max-leads', type=int, default=None)
    parser.add_argument('--industry', type=str, default=None)
    args = parser.parse_args()

    def open_later():
        time.sleep(0.5)
        webbrowser.open(f'http://localhost:{args.port}')

    if args.auto_open:
        threading.Thread(target=open_later, daemon=True).start()

    if args.url and args.description:
        threading.Thread(target=lambda: run_lead_generation(
            description=args.description,
            url=args.url,
            max_leads=args.max_leads,
            event_sink=broker.publish,
            forced_industry=args.industry
        ), daemon=True).start()

    app.run(host='0.0.0.0', port=args.port, threaded=True)


if __name__ == '__main__':
    main()
