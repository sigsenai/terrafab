(function () {
  'use strict';

  var root = document.getElementById('playground-app');
  if (!root) {
    return;
  }

  var endpointGroups = JSON.parse(
    document.getElementById('playground-endpoint-data').textContent
  );
  var queryParamDefs = JSON.parse(
    document.getElementById('playground-query-params').textContent
  );
  var samples = JSON.parse(
    document.getElementById('playground-samples').textContent
  );
  var generations = JSON.parse(
    document.getElementById('playground-generations').textContent
  );

  var baseUrlInput = document.getElementById('playground-base-url');
  var apiKeyInput = document.getElementById('playground-api-key');
  var toggleKeyBtn = document.getElementById('playground-toggle-key');
  var formatSelect = document.getElementById('playground-format');
  var endpointSelect = document.getElementById('playground-endpoint-select');
  var searchInput = document.getElementById('playground-search');
  var endpointsContainer = document.getElementById('playground-endpoint-panel');
  var noResultsEl = document.getElementById('playground-no-results');
  var queryFieldsContainer = document.getElementById('playground-query-fields');
  var quickActionsContainer = document.getElementById('playground-quick-actions');
  var statusEl = document.getElementById('playground-status');
  var headersEl = document.getElementById('playground-headers');
  var bodyEl = document.getElementById('playground-body');
  var htmlPreviewEl = document.getElementById('playground-html-preview');
  var viewTabsEl = document.getElementById('playground-view-tabs');
  var toolbarEl = document.getElementById('playground-toolbar');
  var historyListEl = document.getElementById('playground-history-list');
  var quotaPanel = document.getElementById('playground-quota');
  var quotaCurrentEl = document.getElementById('playground-quota-current');
  var quotaLimitEl = document.getElementById('playground-quota-limit');
  var refreshQuotaBtn = document.getElementById('playground-refresh-quota');
  var copyUrlBtn = document.getElementById('playground-copy-url');
  var copyCurlBtn = document.getElementById('playground-copy-curl');
  var copyBodyBtn = document.getElementById('playground-copy-body');
  var openPageBtn = document.getElementById('playground-open-page');
  var mapPanel = document.getElementById('playground-map-panel');
  var mapEl = document.getElementById('playground-map');
  var playgroundMap = null;
  var playgroundMapLayers = null;

  var storageKey = 'terrafab-playground-api-key';
  var endpointStorageKey = 'terrafab-playground-endpoint';
  var historyKey = 'terrafab-playground-history';
  var maxHistory = 12;
  var activeCard = null;
  var lastRequest = null;
  var lastBodyText = '';
  var lastHtmlPreview = '';
  var lastIsHtml = false;

  if (window.sessionStorage) {
    var storedKey = window.sessionStorage.getItem(storageKey);
    if (storedKey) {
      apiKeyInput.value = storedKey;
    }
    apiKeyInput.addEventListener('change', function () {
      window.sessionStorage.setItem(storageKey, apiKeyInput.value.trim());
    });
  }

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function fieldValue(field) {
    if (field.sample && samples[field.sample]) {
      return samples[field.sample];
    }
    return field.default || '';
  }

  function buildPath(template, fieldValues, card) {
    var path = template.replace(/\{([^}]+)\}/g, function (_match, name) {
      var value = (fieldValues[name] || '').trim();
      return encodeURIComponent(value);
    });

    card.querySelectorAll('[data-suffix]').forEach(function (input) {
      if (input.type === 'checkbox' && input.checked) {
        path += input.dataset.suffix;
      }
    });

    return path;
  }

  function hasFixedExtension(path) {
    return /\.(geojson|kml|wkt|json|map\.html|html)$/i.test(path);
  }

  function applyFormatSuffix(path, endpoint) {
    if (endpoint.fixed_format || hasFixedExtension(path)) {
      return path;
    }
    var format = formatSelect.value;
    if (format === 'map-html') {
      return path + '.map.html';
    }
    if (format === 'html') {
      return path + '.html';
    }
    if (format === 'json-suffix') {
      return path + '.json';
    }
    return path;
  }

  function isAreaIdKey(key) {
    return /^\d+$/.test(key);
  }

  function extractMapSpec(data) {
    if (!data || typeof data !== 'object' || Array.isArray(data)) {
      return null;
    }

    if (data.postcode && typeof data.postcode === 'object' && data.postcode.wgs84_lat) {
      return {
        lat: data.postcode.wgs84_lat,
        lon: data.postcode.wgs84_lon,
        label: data.postcode.postcode || '',
        areaIds: [],
      };
    }

    if (data.wgs84_lat != null && data.wgs84_lon != null) {
      var nestedAreaIds = data.areas && typeof data.areas === 'object'
        ? Object.keys(data.areas).filter(isAreaIdKey)
        : [];
      return {
        lat: data.wgs84_lat,
        lon: data.wgs84_lon,
        label: data.postcode || '',
        areaIds: nestedAreaIds,
      };
    }

    if (data.id && data.name && !data.error) {
      return {
        lat: null,
        lon: null,
        label: data.name,
        areaIds: [String(data.id)],
      };
    }

    var areaIds = Object.keys(data).filter(isAreaIdKey);
    if (areaIds.length) {
      return { lat: null, lon: null, label: '', areaIds: areaIds };
    }

    return null;
  }

  function ensurePlaygroundMap() {
    if (playgroundMap) {
      return;
    }
    if (typeof window.L === 'undefined') {
      return;
    }
    L.Icon.Default.prototype.options.imagePath = '/static/terrafab/leaflet/images/';
    playgroundMap = new L.Map(mapEl);
    playgroundMap.attributionControl.setPrefix('');
    playgroundMap.addLayer(new L.TileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18,
      attribution: '&copy; OpenStreetMap contributors',
    }));
    playgroundMapLayers = L.featureGroup().addTo(playgroundMap);
  }

  function clearResponseMap() {
    if (playgroundMapLayers) {
      playgroundMapLayers.clearLayers();
    }
    mapPanel.hidden = true;
  }

  function fitPlaygroundMap() {
    if (!playgroundMap || !playgroundMapLayers || playgroundMapLayers.getLayers().length === 0) {
      return;
    }
    playgroundMap.fitBounds(playgroundMapLayers.getBounds().pad(0.1));
  }

  function fetchAreaGeoJson(areaId) {
    var baseUrl = baseUrlInput.value.replace(/\/$/, '');
    var apiKey = apiKeyInput.value.trim();
    var url = baseUrl + '/area/' + areaId + '.geojson?simplify_tolerance=0.0001';
    if (apiKey) {
      url += (url.indexOf('?') === -1 ? '?' : '&') + 'api_key=' + encodeURIComponent(apiKey);
    }
    var headers = {};
    if (apiKey) {
      headers['X-Api-Key'] = apiKey;
    }
    return fetch(url, { headers: headers }).then(function (response) {
      if (!response.ok) {
        return null;
      }
      return response.json();
    });
  }

  async function renderJsonMap(bodyText) {
    clearResponseMap();
    var data;
    try {
      data = JSON.parse(bodyText);
    } catch (error) {
      return;
    }

    var spec = extractMapSpec(data);
    if (!spec || typeof window.L === 'undefined') {
      return;
    }

    ensurePlaygroundMap();
    mapPanel.hidden = false;

    if (spec.lat != null && spec.lon != null) {
      var point = new L.LatLng(spec.lat, spec.lon);
      var marker = new L.Marker(point);
      if (spec.label) {
        marker.bindPopup(spec.label);
      }
      playgroundMapLayers.addLayer(marker);
      if (!spec.areaIds.length) {
        playgroundMap.setView(point, 12);
      }
    }

    var geojsonLayers = await Promise.all(spec.areaIds.map(fetchAreaGeoJson));
    geojsonLayers.forEach(function (geojson, index) {
      if (!geojson) {
        return;
      }
      var layer = new L.GeoJSON(geojson);
      layer.bindPopup(spec.areaIds[index]);
      playgroundMapLayers.addLayer(layer);
    });

    window.setTimeout(function () {
      if (playgroundMap) {
        playgroundMap.invalidateSize();
      }
      fitPlaygroundMap();
    }, 50);
  }

  function updateOpenPageLink() {
    if (!lastRequest || !lastRequest.url) {
      openPageBtn.hidden = true;
      return;
    }
    openPageBtn.href = lastRequest.url;
    openPageBtn.hidden = false;
  }

  function collectFieldValues(card) {
    var fieldValues = {};
    card.querySelectorAll('[data-field]').forEach(function (input) {
      if (input.type === 'checkbox') {
        return;
      }
      fieldValues[input.dataset.field] = input.value;
    });
    return fieldValues;
  }

  function collectQueryParams() {
    var params = new URLSearchParams();
    queryParamDefs.forEach(function (def) {
      var input = document.getElementById('playground-query-' + def.name);
      if (!input) {
        return;
      }
      var value = input.value.trim();
      if (value) {
        params.set(def.name, value);
      }
    });
    return params;
  }

  function buildRequestUrl(endpoint, card, includeApiKey) {
    var fieldValues = collectFieldValues(card);
    var baseUrl = baseUrlInput.value.replace(/\/$/, '');
    var path = applyFormatSuffix(buildPath(endpoint.path, fieldValues, card), endpoint);
    var params = collectQueryParams();
    var apiKey = apiKeyInput.value.trim();
    if (includeApiKey && apiKey) {
      params.set('api_key', apiKey);
    }
    var query = params.toString();
    return baseUrl + path + (query ? '?' + query : '');
  }

  function updateCardPreview(card) {
    var endpoint = findEndpoint(card.dataset.endpointId);
    if (!endpoint) {
      return;
    }
    var preview = card.querySelector('.playground-card__preview-url');
    if (!preview) {
      return;
    }
    preview.textContent = buildRequestUrl(endpoint, card, false);
  }

  function renderGenerationSelect(def) {
    var options = '<option value="">Default (current)</option>';
    generations.forEach(function (generation) {
      var label = String(generation.id);
      if (generation.description) {
        label += ' — ' + generation.description;
      }
      if (generation.active) {
        label += ' (active)';
      }
      options += (
        '<option value="' + escapeHtml(String(generation.id)) + '">' +
        escapeHtml(label) +
        '</option>'
      );
    });
    return (
      '<div class="playground__field playground__field--inline">' +
      '<label for="playground-query-' + escapeHtml(def.name) + '">' + escapeHtml(def.label) + '</label>' +
      '<select id="playground-query-' + escapeHtml(def.name) + '">' + options + '</select>' +
      '</div>'
    );
  }

  function renderQueryFields() {
    queryFieldsContainer.innerHTML = queryParamDefs.map(function (def) {
      if (def.input === 'generation') {
        return renderGenerationSelect(def);
      }
      return (
        '<div class="playground__field playground__field--inline">' +
        '<label for="playground-query-' + escapeHtml(def.name) + '">' + escapeHtml(def.label) + '</label>' +
        '<input id="playground-query-' + escapeHtml(def.name) + '" type="text" placeholder="' + escapeHtml(def.placeholder || '') + '">' +
        '</div>'
      );
    }).join('');
  }

  function renderField(field) {
    if (field.type === 'checkbox') {
      return (
        '<label class="playground__checkbox">' +
        '<input type="checkbox" data-suffix="' + escapeHtml(field.suffix || '') + '">' +
        escapeHtml(field.label) +
        '</label>'
      );
    }
    var value = fieldValue(field);
    return (
      '<div class="playground__field playground__field--inline">' +
      '<label>' + escapeHtml(field.label) + '</label>' +
      '<input type="text" data-field="' + escapeHtml(field.name) + '" placeholder="' + escapeHtml(field.placeholder || '') + '" value="' + escapeHtml(value) + '">' +
      '</div>'
    );
  }

  function renderEndpointCard(endpoint) {
    var fieldsHtml = endpoint.fields.map(renderField).join('');
    var noteHtml = endpoint.note
      ? '<p class="playground__hint">' + escapeHtml(endpoint.note) + '</p>'
      : '';

    return (
      '<article class="playground-card" data-endpoint-id="' + escapeHtml(endpoint.id) + '">' +
      '<header class="playground-card__header">' +
      '<span class="playground-card__method">' + escapeHtml(endpoint.method) + '</span>' +
      '<h4 class="playground-card__title">' + escapeHtml(endpoint.title) + '</h4>' +
      '</header>' +
      '<p class="playground-card__path"><code>' + escapeHtml(endpoint.path) + '</code></p>' +
      (endpoint.description ? '<p class="playground__hint">' + escapeHtml(endpoint.description) + '</p>' : '') +
      noteHtml +
      fieldsHtml +
      '<p class="playground-card__preview"><span class="playground-card__preview-label">URL</span> <code class="playground-card__preview-url"></code></p>' +
      '<button type="button" class="btn playground-card__send">Send request</button>' +
      '</article>'
    );
  }

  function endpointHaystack(endpoint) {
    return [
      endpoint.title,
      endpoint.path,
      endpoint.description || '',
      endpoint.note || '',
    ].join(' ').toLowerCase();
  }

  function renderEndpointSelect() {
    endpointSelect.innerHTML = endpointGroups.map(function (group) {
      var options = group.endpoints.map(function (endpoint) {
        return (
          '<option value="' + escapeHtml(endpoint.id) + '" data-group="' + escapeHtml(group.id) + '">' +
          escapeHtml(endpoint.title) + ' — ' + escapeHtml(endpoint.path) +
          '</option>'
        );
      }).join('');
      return (
        '<optgroup label="' + escapeHtml(group.title) + '" data-group-id="' + escapeHtml(group.id) + '">' +
        options +
        '</optgroup>'
      );
    }).join('');
  }

  function getSelectedEndpointId() {
    return endpointSelect.value;
  }

  function selectEndpoint(endpointId) {
    var option = endpointSelect.querySelector('option[value="' + endpointId + '"]');
    if (!option || option.hidden) {
      return false;
    }
    endpointSelect.value = endpointId;
    if (window.sessionStorage) {
      window.sessionStorage.setItem(endpointStorageKey, endpointId);
    }
    showSelectedEndpoint();
    return true;
  }

  function showSelectedEndpoint() {
    var endpointId = getSelectedEndpointId();
    var endpoint = findEndpoint(endpointId);
    if (!endpoint) {
      endpointsContainer.innerHTML = '';
      return;
    }

    endpointsContainer.innerHTML = renderEndpointCard(endpoint);
    var card = endpointsContainer.querySelector('.playground-card');
    if (card) {
      updateCardPreview(card);
      setActiveCard(card);
    }
  }

  function renderEndpoints() {
    renderEndpointSelect();

    var storedEndpoint = window.sessionStorage
      ? window.sessionStorage.getItem(endpointStorageKey)
      : null;
    if (storedEndpoint && findEndpoint(storedEndpoint)) {
      endpointSelect.value = storedEndpoint;
    } else {
      endpointSelect.value = endpointGroups[0].endpoints[0].id;
    }

    showSelectedEndpoint();
  }

  function renderQuickActions() {
    var quickEndpoints = [];
    endpointGroups.forEach(function (group) {
      group.endpoints.forEach(function (endpoint) {
        if (endpoint.quick) {
          quickEndpoints.push(endpoint);
        }
      });
    });

    quickActionsContainer.innerHTML = quickEndpoints.map(function (endpoint) {
      return (
        '<button type="button" class="btn btn--small playground-quick__btn" data-endpoint-id="' + escapeHtml(endpoint.id) + '">' +
        escapeHtml(endpoint.title) +
        '</button>'
      );
    }).join('');
  }

  function findEndpoint(endpointId) {
    var found = null;
    endpointGroups.some(function (group) {
      return group.endpoints.some(function (endpoint) {
        if (endpoint.id === endpointId) {
          found = endpoint;
          return true;
        }
        return false;
      });
    });
    return found;
  }

  function findCardForEndpoint(endpointId) {
    var card = endpointsContainer.querySelector('.playground-card');
    if (card && card.dataset.endpointId === endpointId) {
      return card;
    }
    if (selectEndpoint(endpointId)) {
      return endpointsContainer.querySelector('.playground-card');
    }
    return null;
  }

  function setActiveCard(card) {
    if (activeCard) {
      activeCard.classList.remove('playground-card--active');
    }
    activeCard = card;
    if (activeCard) {
      activeCard.classList.add('playground-card--active');
    }
  }

  function setStatus(message, state) {
    statusEl.textContent = message;
    statusEl.className = 'playground__status playground__status--' + state;
  }

  function renderHeaders(headers) {
    var entries = [
      ['X-Quota-Current', headers.get('X-Quota-Current')],
      ['X-Quota-Limit', headers.get('X-Quota-Limit')],
      ['X-API-Version', headers.get('X-API-Version')],
      ['Content-Type', headers.get('Content-Type')],
      ['Retry-After', headers.get('Retry-After')],
    ].filter(function (entry) {
      return entry[1];
    });

    if (!entries.length) {
      headersEl.hidden = true;
      headersEl.innerHTML = '';
      return;
    }

    headersEl.hidden = false;
    headersEl.innerHTML = entries.map(function (entry) {
      return '<dt>' + escapeHtml(entry[0]) + '</dt><dd>' + escapeHtml(entry[1]) + '</dd>';
    }).join('');
  }

  function updateQuotaFromHeaders(headers) {
    var current = headers.get('X-Quota-Current');
    var limit = headers.get('X-Quota-Limit');
    if (current !== null || limit !== null) {
      quotaPanel.hidden = false;
      quotaCurrentEl.textContent = current || '—';
      quotaLimitEl.textContent = limit || '—';
    }
  }

  function formatBody(text, contentType) {
    if (!text) {
      return '';
    }
    if (contentType && contentType.indexOf('json') !== -1) {
      try {
        return JSON.stringify(JSON.parse(text), null, 2);
      } catch (error) {
        return text;
      }
    }
    return text;
  }

  function isHtmlResponse(contentType, bodyText) {
    if (contentType && contentType.indexOf('html') !== -1) {
      return true;
    }
    return /^\s*</.test(bodyText);
  }

  function prepareHtmlForPreview(html) {
    if (!html) {
      return '<!DOCTYPE html><html><body><p>Empty response</p></body></html>';
    }

    var baseHref = window.location.origin + '/';
    var baseTag = '<base href="' + baseHref + '">';

    if (/<head[\s>]/i.test(html)) {
      return html.replace(/<head([^>]*)>/i, '<head$1>' + baseTag);
    }
    if (/<html[\s>]/i.test(html)) {
      return html.replace(
        /<html([^>]*)>/i,
        '<html$1><head>' + baseTag + '<meta charset="utf-8"></head>'
      );
    }
    return (
      '<!DOCTYPE html><html><head>' + baseTag +
      '<meta charset="utf-8"></head><body>' + html + '</body></html>'
    );
  }

  function shouldLoadPreviewInIframe(url, html) {
    return Boolean(url && /id=["']leaflet["']|L\.Map\(/i.test(html));
  }

  function updateHtmlPreview(html, url) {
    lastHtmlPreview = html;
    htmlPreviewEl.removeAttribute('srcdoc');
    if (shouldLoadPreviewInIframe(url, html)) {
      htmlPreviewEl.src = url;
      return;
    }
    htmlPreviewEl.removeAttribute('src');
    htmlPreviewEl.srcdoc = prepareHtmlForPreview(html);
  }

  function setResponseView(view) {
    viewTabsEl.querySelectorAll('.playground__view-tab').forEach(function (tab) {
      tab.classList.toggle('playground__view-tab--active', tab.dataset.view === view);
    });
    bodyEl.hidden = view !== 'body';
    htmlPreviewEl.hidden = view !== 'html';
    if (view === 'html' && lastHtmlPreview) {
      updateHtmlPreview(
        lastHtmlPreview,
        lastRequest ? lastRequest.url : ''
      );
    }
  }

  function showResponse(bodyText, contentType) {
    lastBodyText = bodyText;
    lastIsHtml = isHtmlResponse(contentType, bodyText);
    var formatted = formatBody(bodyText, contentType);

    bodyEl.textContent = formatted;
    toolbarEl.hidden = false;
    updateOpenPageLink();
    clearResponseMap();

    if (lastIsHtml) {
      viewTabsEl.hidden = false;
      updateHtmlPreview(bodyText, lastRequest ? lastRequest.url : '');
      setResponseView('html');
    } else {
      viewTabsEl.hidden = true;
      lastHtmlPreview = '';
      htmlPreviewEl.removeAttribute('srcdoc');
      htmlPreviewEl.removeAttribute('src');
      setResponseView('body');
      renderJsonMap(bodyText);
    }
  }

  function pushHistory(entry) {
    var history = [];
    if (window.sessionStorage) {
      try {
        history = JSON.parse(window.sessionStorage.getItem(historyKey) || '[]');
      } catch (error) {
        history = [];
      }
    }
    history.unshift(entry);
    history = history.slice(0, maxHistory);
    if (window.sessionStorage) {
      window.sessionStorage.setItem(historyKey, JSON.stringify(history));
    }
    renderHistory(history);
  }

  function renderHistory(history) {
    if (!history.length) {
      historyListEl.innerHTML = '<li class="playground-history__empty">No requests yet.</li>';
      return;
    }
    historyListEl.innerHTML = history.map(function (entry, index) {
      var stateClass = entry.ok ? 'playground-history__item--ok' : 'playground-history__item--error';
      return (
        '<li class="playground-history__item ' + stateClass + '">' +
        '<button type="button" class="playground-history__replay" data-history-index="' + index + '">' +
        '<span class="playground-history__status">' + escapeHtml(String(entry.status)) + '</span> ' +
        '<span class="playground-history__title">' + escapeHtml(entry.title) + '</span>' +
        '<span class="playground-history__meta">' + escapeHtml(entry.duration + 'ms · ' + entry.when) + '</span>' +
        '</button></li>'
      );
    }).join('');
  }

  function loadHistory() {
    var history = [];
    if (window.sessionStorage) {
      try {
        history = JSON.parse(window.sessionStorage.getItem(historyKey) || '[]');
      } catch (error) {
        history = [];
      }
    }
    renderHistory(history);
  }

  async function copyText(text, button, successLabel) {
    try {
      await navigator.clipboard.writeText(text);
      var original = button.textContent;
      button.textContent = successLabel;
      window.setTimeout(function () {
        button.textContent = original;
      }, 1200);
    } catch (error) {
      window.prompt('Copy:', text);
    }
  }

  function buildCurl(url) {
    var apiKey = apiKeyInput.value.trim();
    var parts = ['curl -sS'];
    if (apiKey) {
      parts.push('-H ' + JSON.stringify('X-Api-Key: ' + apiKey));
    }
    parts.push(JSON.stringify(url));
    return parts.join(' ');
  }

  async function fetchQuota() {
    var baseUrl = baseUrlInput.value.replace(/\/$/, '');
    var apiKey = apiKeyInput.value.trim();
    var url = baseUrl + '/quota';
    var headers = {};
    if (apiKey) {
      headers['X-Api-Key'] = apiKey;
      url += '?api_key=' + encodeURIComponent(apiKey);
    }

    try {
      var response = await fetch(url, { headers: headers });
      updateQuotaFromHeaders(response.headers);
      if (response.ok) {
        var data = await response.json();
        quotaPanel.hidden = false;
        quotaCurrentEl.textContent = data.current;
        quotaLimitEl.textContent = data.limit;
      }
    } catch (error) {
      // Quota widget is optional; ignore failures.
    }
  }

  async function sendRequest(endpoint, card) {
    var fieldValues = collectFieldValues(card);
    var requiredFields = endpoint.fields.filter(function (field) {
      return field.type !== 'checkbox';
    });
    var missing = requiredFields.filter(function (field) {
      return !(fieldValues[field.name] || '').trim();
    });
    if (missing.length) {
      setStatus('Fill in: ' + missing.map(function (field) { return field.label; }).join(', '), 'error');
      return;
    }

    var url = buildRequestUrl(endpoint, card, true);
    var apiKey = apiKeyInput.value.trim();
    setActiveCard(card);
    setStatus('Sending ' + endpoint.method + ' ' + url, 'loading');
    bodyEl.hidden = true;
    htmlPreviewEl.hidden = true;
    viewTabsEl.hidden = true;
    headersEl.hidden = true;
    toolbarEl.hidden = true;

    var requestHeaders = {};
    if (apiKey) {
      requestHeaders['X-Api-Key'] = apiKey;
    }

    lastRequest = { url: url, method: endpoint.method, apiKey: apiKey };

    var started = performance.now();
    try {
      var response = await fetch(url, {
        method: endpoint.method,
        headers: requestHeaders,
        redirect: 'follow',
      });
      var duration = Math.round(performance.now() - started);
      var contentType = response.headers.get('Content-Type') || '';
      var bodyText = await response.text();

      renderHeaders(response.headers);
      updateQuotaFromHeaders(response.headers);
      showResponse(bodyText, contentType);

      var statusMessage = response.status + ' ' + response.statusText + ' · ' + duration + 'ms';
      if (response.ok) {
        setStatus(statusMessage + ' — ' + url, 'success');
      } else {
        setStatus(statusMessage + ' — ' + url, 'error');
      }

      pushHistory({
        title: endpoint.title,
        url: url,
        status: response.status,
        ok: response.ok,
        duration: duration,
        when: new Date().toLocaleTimeString(),
      });

      document.querySelector('.playground__results').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    } catch (error) {
      bodyEl.hidden = false;
      bodyEl.textContent = String(error);
      setStatus('Request failed: ' + error.message, 'error');
    }
  }

  function filterEndpoints(query) {
    var normalized = query.trim().toLowerCase();
    var visibleCount = 0;
    var firstVisibleId = null;

    endpointSelect.querySelectorAll('optgroup').forEach(function (group) {
      var groupVisible = false;
      group.querySelectorAll('option').forEach(function (option) {
        var endpoint = findEndpoint(option.value);
        var visible = !normalized || endpointHaystack(endpoint).indexOf(normalized) !== -1;
        option.hidden = !visible;
        if (visible) {
          groupVisible = true;
          visibleCount += 1;
          if (!firstVisibleId) {
            firstVisibleId = option.value;
          }
        }
      });
      group.hidden = !groupVisible;
    });

    noResultsEl.hidden = visibleCount !== 0;
    endpointsContainer.hidden = visibleCount === 0;

    var current = endpointSelect.querySelector('option[value="' + endpointSelect.value + '"]');
    if (!current || current.hidden) {
      if (firstVisibleId) {
        selectEndpoint(firstVisibleId);
      } else {
        endpointsContainer.innerHTML = '';
      }
    }
  }

  endpointsContainer.addEventListener('click', function (event) {
    var button = event.target.closest('.playground-card__send');
    if (!button) {
      return;
    }
    var card = button.closest('.playground-card');
    var endpoint = findEndpoint(card.dataset.endpointId);
    if (endpoint) {
      sendRequest(endpoint, card);
    }
  });

  endpointsContainer.addEventListener('input', function (event) {
    var card = event.target.closest('.playground-card');
    if (card) {
      updateCardPreview(card);
    }
  });

  endpointsContainer.addEventListener('change', function (event) {
    var card = event.target.closest('.playground-card');
    if (card) {
      updateCardPreview(card);
    }
  });

  quickActionsContainer.addEventListener('click', function (event) {
    var button = event.target.closest('.playground-quick__btn');
    if (!button) {
      return;
    }
    var endpointId = button.dataset.endpointId;
    var card = findCardForEndpoint(endpointId);
    var endpoint = findEndpoint(endpointId);
    if (card && endpoint) {
      sendRequest(endpoint, card);
    }
  });

  endpointSelect.addEventListener('change', function () {
    if (window.sessionStorage) {
      window.sessionStorage.setItem(endpointStorageKey, endpointSelect.value);
    }
    showSelectedEndpoint();
  });

  searchInput.addEventListener('input', function () {
    filterEndpoints(searchInput.value);
  });

  [baseUrlInput, formatSelect].forEach(function (input) {
    input.addEventListener('change', function () {
      var card = endpointsContainer.querySelector('.playground-card');
      if (card) {
        updateCardPreview(card);
      }
    });
  });

  queryFieldsContainer.addEventListener('input', function () {
    var card = endpointsContainer.querySelector('.playground-card');
    if (card) {
      updateCardPreview(card);
    }
  });

  toggleKeyBtn.addEventListener('click', function () {
    var showing = apiKeyInput.type === 'text';
    apiKeyInput.type = showing ? 'password' : 'text';
    toggleKeyBtn.textContent = showing ? 'Show' : 'Hide';
    toggleKeyBtn.setAttribute('aria-label', showing ? 'Show API key' : 'Hide API key');
  });

  refreshQuotaBtn.addEventListener('click', fetchQuota);

  viewTabsEl.addEventListener('click', function (event) {
    var tab = event.target.closest('.playground__view-tab');
    if (tab) {
      setResponseView(tab.dataset.view);
    }
  });

  copyUrlBtn.addEventListener('click', function () {
    if (lastRequest) {
      copyText(lastRequest.url, copyUrlBtn, 'Copied');
    }
  });

  copyCurlBtn.addEventListener('click', function () {
    if (lastRequest) {
      copyText(buildCurl(lastRequest.url), copyCurlBtn, 'Copied');
    }
  });

  copyBodyBtn.addEventListener('click', function () {
    if (lastBodyText) {
      copyText(lastBodyText, copyBodyBtn, 'Copied');
    }
  });

  historyListEl.addEventListener('click', function (event) {
    var button = event.target.closest('.playground-history__replay');
    if (!button) {
      return;
    }
    var history = JSON.parse(window.sessionStorage.getItem(historyKey) || '[]');
    var entry = history[Number(button.dataset.historyIndex)];
    if (!entry) {
      return;
    }
    setStatus('Replaying ' + entry.url, 'loading');
    fetch(entry.url, {
      headers: apiKeyInput.value.trim() ? { 'X-Api-Key': apiKeyInput.value.trim() } : {},
    }).then(function (response) {
      return response.text().then(function (bodyText) {
        renderHeaders(response.headers);
        showResponse(bodyText, response.headers.get('Content-Type') || '');
        setStatus(entry.status + ' — ' + entry.url, entry.ok ? 'success' : 'error');
      });
    }).catch(function (error) {
      setStatus('Replay failed: ' + error.message, 'error');
    });
  });

  renderQueryFields();
  renderEndpoints();
  renderQuickActions();
  loadHistory();
  fetchQuota();
})();
