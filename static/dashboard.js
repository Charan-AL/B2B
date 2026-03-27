(function(){
  var logEl = document.getElementById('log');
  var urlList = document.getElementById('urlList');
  var statusEl = document.getElementById('status');
  var es = null;

  function appendLog(obj) {
    try {
      var ui = (obj && obj.ui) ? obj.ui : null;
      var msg = ui && ui.message ? ui.message : ('[' + (obj.ts || '') + '] ' + (obj.type || 'event'));
      logEl.textContent = (logEl.textContent || '') + msg + '\n';
      logEl.scrollTop = logEl.scrollHeight;
    } catch (e) {
      console.error('Error appending log:', e);
    }
  }

  function connectEventSource() {
    try {
      es = new EventSource('/events');

      es.onopen = function() {
        appendLog({type: 'Connected to live events', ui: {message: 'Connected to live events'}});
      };

      es.onmessage = function(e) {
        try {
          var obj = JSON.parse(e.data);
          appendLog(obj);
          if (obj.type === 'leads_found' && Array.isArray(obj.urls)) {
            urlList.innerHTML = '';
            obj.urls.forEach(function(u){
              var li = document.createElement('li');
              li.textContent = u;
              urlList.appendChild(li);
            });
          }
          if (obj.type === 'lead_start' && obj.url) {
            var li = document.createElement('li');
            li.textContent = obj.url;
            urlList.appendChild(li);
          }
          if (obj.type === 'pipeline_complete') {
            statusEl.textContent = 'Completed. Success: ' + obj.successful + ', Failed: ' + obj.failed;
          }
        } catch (err) {
          console.error('Error processing event:', err);
        }
      };

      es.onerror = function() {
        appendLog({type: 'Connection interrupted', ui: {message: 'Connection interrupted - reconnecting...'}});
        es.close();
        setTimeout(connectEventSource, 3000);
      };
    } catch (err) {
      console.error('Error connecting to EventSource:', err);
      statusEl.textContent = 'Connection error: ' + err.message;
    }
  }

  connectEventSource();

  document.getElementById('start').addEventListener('click', function(){
    var url = document.getElementById('url').value.trim();
    var desc = document.getElementById('desc').value.trim();
    var max = document.getElementById('max').value;
    var ind = document.getElementById('industry').value.trim();

    if (!url || !desc) {
      statusEl.textContent = 'Error: Website URL and Description are required';
      return;
    }

    statusEl.textContent = 'Starting...';
    logEl.textContent = '';
    urlList.innerHTML = '';

    fetch('/start', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: url, description: desc, max_leads: max ? Number(max) : null, industry: ind || null })
    })
    .then(function(r){ return r.json(); })
    .then(function(data){
      statusEl.textContent = data.ok ? 'Running...' : (data.error || 'Error');
      if (!data.ok) {
        appendLog({type: 'error', ui: {message: data.error || 'Error starting scan'}});
      }
    })
    .catch(function(err){
      statusEl.textContent = 'Error: ' + err.message;
      appendLog({type: 'error', ui: {message: 'Error starting scan: ' + err.message}});
    });
  });

  var beastLog = document.getElementById('beast-log');
  var beastStatus = document.getElementById('beast-status');
  var beastUrlList = document.getElementById('beastUrlList');
  var beastStartBtn = document.getElementById('beast-start');
  var beastStopBtn = document.getElementById('beast-stop');
  var beastModeActive = false;

  function appendBeastLog(obj) {
    try {
      var ui = (obj && obj.ui) ? obj.ui : null;
      var msg = ui && ui.message ? ui.message : ('[' + (obj.ts || '') + '] ' + (obj.type || 'event'));
      beastLog.textContent = (beastLog.textContent || '') + msg + '\n';
      beastLog.scrollTop = beastLog.scrollHeight;
    } catch (e) {
      console.error('Error appending beast log:', e);
    }
  }

  beastStartBtn.addEventListener('click', function(){
    var url = document.getElementById('beast-url').value.trim();
    var desc = document.getElementById('beast-desc').value.trim();
    var industry = document.getElementById('beast-industry').value.trim();
    var range = document.getElementById('beast-range').value;
    var maxLeads = document.getElementById('beast-max-leads').value;

    if (!url || !desc || !industry) {
      beastStatus.textContent = 'Error: Website URL, Description, and Industry are required';
      return;
    }

    beastStatus.textContent = 'Starting Beast Mode...';
    beastLog.textContent = '';
    beastUrlList.innerHTML = '';
    beastModeActive = true;
    beastStartBtn.style.display = 'none';
    beastStopBtn.style.display = 'block';

    fetch('/start-beast-mode', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        url: url,
        description: desc,
        industry: industry,
        range: range ? Number(range) : 100,
        max_leads: maxLeads ? Number(maxLeads) : 1
      })
    })
    .then(function(r){ return r.json(); })
    .then(function(data){
      if (data.ok) {
        beastStatus.textContent = 'Beast Mode running...';
        appendBeastLog({type: 'info', ui: {message: 'Beast Mode started - scanning ' + data.range + ' websites'}});
      } else {
        beastStatus.textContent = data.error || 'Error starting Beast Mode';
        appendBeastLog({type: 'error', ui: {message: data.error || 'Error starting Beast Mode'}});
        beastModeActive = false;
        beastStartBtn.style.display = 'block';
        beastStopBtn.style.display = 'none';
      }
    })
    .catch(function(err){
      beastStatus.textContent = 'Error: ' + err.message;
      appendBeastLog({type: 'error', ui: {message: 'Error: ' + err.message}});
      beastModeActive = false;
      beastStartBtn.style.display = 'block';
      beastStopBtn.style.display = 'none';
    });
  });

  beastStopBtn.addEventListener('click', function(){
    beastModeActive = false;
    fetch('/stop-beast-mode', {method: 'POST'})
    .then(r => r.json())
    .then(data => {
      beastStatus.textContent = 'Beast Mode stopped';
      appendBeastLog({type: 'warn', ui: {message: 'Beast Mode stopped by user'}});
      beastStartBtn.style.display = 'block';
      beastStopBtn.style.display = 'none';
    });
  });

  var beastEventSource = null;

  function connectBeastEventSource() {
    if (beastEventSource) {
      beastEventSource.close();
    }
    try {
      beastEventSource = new EventSource('/events');

      beastEventSource.onmessage = function(e) {
        try {
          var obj = JSON.parse(e.data);
          if (obj.type && obj.type.startsWith('beast_')) {
            appendBeastLog(obj);
            if (obj.type === 'beast_lead_found' && obj.url) {
              var li = document.createElement('li');
              li.textContent = obj.url;
              beastUrlList.appendChild(li);
            }
            if (obj.type === 'beast_complete') {
              beastStatus.textContent = 'Completed. Scanned: ' + obj.total + ', Success: ' + obj.successful + ', Failed: ' + obj.failed;
              beastModeActive = false;
              beastStartBtn.style.display = 'block';
              beastStopBtn.style.display = 'none';
            }
          }
        } catch (err) {
          console.error('Error processing beast event:', err);
        }
      };

      beastEventSource.onerror = function() {
        if (beastModeActive) {
          appendBeastLog({type: 'warn', ui: {message: 'Connection interrupted - reconnecting...'}});
          beastEventSource.close();
          setTimeout(connectBeastEventSource, 3000);
        }
      };
    } catch (err) {
      console.error('Error connecting to Beast EventSource:', err);
    }
  }

  connectBeastEventSource();
})();
