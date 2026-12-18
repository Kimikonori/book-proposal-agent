/**
 * Google Apps Script 백엔드 브리지 (GAS/code.gs)
 * - PropertiesService('PYTHON_SERVER_URL')에서 Cloud Run 서버 URL을 읽어 통신한다.
 * - UrlFetchApp 호출은 모두 try-catch로 처리하여 표준 JSON 응답을 반환한다.
 * - doPost(e) 웹훅으로 Cloud Run 배포 URL 자동 동기화(gas-url-sync)를 지원한다.
 */

var PROP_PYTHON_SERVER_URL = 'PYTHON_SERVER_URL';

/**
 * 웹앱 GET 진입점: index.html을 렌더링한다.
 */
function doGet(e) {
  return HtmlService.createHtmlOutputFromFile('index')
    .setTitle('협업 멀티 에이전트 — 도서 목차 및 출간 기획서 생성기')
    .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.ALLOWALL)
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

/**
 * Cloud Run URL 자동 동기화 웹훅 (gas-url-sync 스킬 호환).
 * POST JSON: { "serviceName": "...", "serviceUrl": "https://..." }
 */
function doPost(e) {
  try {
    var rawBody = (e && e.postData && e.postData.contents) ? e.postData.contents : '{}';
    var payload = JSON.parse(rawBody);
    var incomingUrl = (payload.serviceUrl || payload.pythonServerUrl || '').trim().replace(/\/+$/, '');
    if (!incomingUrl || !/^https?:\/\//i.test(incomingUrl)) {
      return ContentService.createTextOutput(JSON.stringify({
        status: 'error',
        message: '유효한 serviceUrl(http:// 또는 https://)이 필요합니다.'
      })).setMimeType(ContentService.MimeType.JSON);
    }
    PropertiesService.getScriptProperties().setProperty(PROP_PYTHON_SERVER_URL, incomingUrl);
    return ContentService.createTextOutput(JSON.stringify({
      status: 'ok',
      property: PROP_PYTHON_SERVER_URL,
      serviceUrl: incomingUrl
    })).setMimeType(ContentService.MimeType.JSON);
  } catch (err) {
    return ContentService.createTextOutput(JSON.stringify({
      status: 'error',
      message: String(err)
    })).setMimeType(ContentService.MimeType.JSON);
  }
}

/**
 * 스크립트 속성에서 PYTHON_SERVER_URL 설정 여부만 안전하게 조회한다.
 */
function getServerConfigStatus() {
  var baseUrl = (PropertiesService.getScriptProperties().getProperty(PROP_PYTHON_SERVER_URL) || '')
    .trim()
    .replace(/\/+$/, '');
  return {
    status: 'ok',
    configured: Boolean(baseUrl),
    serverUrl: baseUrl
  };
}

/**
 * 스크립트 속성에 PYTHON_SERVER_URL을 저장하고 즉시 /health를 검증한다.
 */
function savePythonServerUrl(rawUrl) {
  try {
    var normalized = String(rawUrl || '').trim().replace(/\/+$/, '');
    if (!normalized || !/^https?:\/\//i.test(normalized)) {
      return {
        status: 'error',
        connected: false,
        message: '유효한 서버 URL(https://... 또는 http://...)을 입력해 주세요.'
      };
    }
    PropertiesService.getScriptProperties().setProperty(PROP_PYTHON_SERVER_URL, normalized);
    return checkPythonServerHealth();
  } catch (err) {
    return {
      status: 'error',
      connected: false,
      message: String(err)
    };
  }
}

/**
 * 내부 공통 REST 호출 유틸리티.
 */
function callPythonApi_(path, method, payloadObj) {
  var baseUrl = (PropertiesService.getScriptProperties().getProperty(PROP_PYTHON_SERVER_URL) || '')
    .trim()
    .replace(/\/+$/, '');
  if (!baseUrl) {
    return {
      status: 'error',
      connected: false,
      message: '스크립트 속성 PYTHON_SERVER_URL이 설정되지 않았습니다.'
    };
  }

  var url = baseUrl + path;
  var options = {
    method: method || 'get',
    muteHttpExceptions: true,
    headers: {
      'Accept': 'application/json'
    }
  };
  if (payloadObj !== undefined && payloadObj !== null) {
    options.contentType = 'application/json';
    options.payload = JSON.stringify(payloadObj);
  }

  try {
    var res = UrlFetchApp.fetch(url, options);
    var code = res.getResponseCode();
    var text = res.getContentText() || '';
    var parsed = null;
    try {
      parsed = text ? JSON.parse(text) : {};
    } catch (parseErr) {
      parsed = { raw: text };
    }

    if (code >= 200 && code < 300) {
      return {
        status: 'ok',
        httpCode: code,
        data: parsed
      };
    }
    return {
      status: 'error',
      httpCode: code,
      message: (parsed && (parsed.detail || parsed.message)) ? String(parsed.detail || parsed.message) : ('HTTP ' + code),
      data: parsed
    };
  } catch (err) {
    return {
      status: 'error',
      connected: false,
      message: 'Python 서버 통신 오류: ' + String(err)
    };
  }
}

/**
 * 시작 시 자동 확인 및 수동 연결하기 버튼용 /health 호출.
 */
function checkPythonServerHealth() {
  var baseUrl = (PropertiesService.getScriptProperties().getProperty(PROP_PYTHON_SERVER_URL) || '')
    .trim()
    .replace(/\/+$/, '');
  if (!baseUrl) {
    return {
      status: 'error',
      connected: false,
      configured: false,
      serverUrl: '',
      message: 'PYTHON_SERVER_URL이 설정되지 않았습니다. 상단 서버 설정에서 Cloud Run URL을 등록해 주세요.'
    };
  }

  var result = callPythonApi_('/health', 'get', null);
  if (result.status === 'ok') {
    return {
      status: 'connected',
      connected: true,
      configured: true,
      serverUrl: baseUrl,
      data: result.data
    };
  }
  return {
    status: 'error',
    connected: false,
    configured: true,
    serverUrl: baseUrl,
    message: result.message || '서버 연결 확인에 실패했습니다.'
  };
}

/**
 * 협업 멀티 에이전트 목차 생성 또는 수정 피드백 반영 (/api/outline).
 */
function requestOutlineGeneration(payload) {
  return callPythonApi_('/api/outline', 'post', {
    topic: String((payload && payload.topic) || ''),
    target_audience: String((payload && payload.target_audience) || ''),
    user_requirements: String((payload && payload.user_requirements) || ''),
    session_id: (payload && payload.session_id) ? String(payload.session_id) : null,
    user_feedback: String((payload && payload.user_feedback) || '')
  });
}

/**
 * 최종 목차 승인(is_approved = True) -> communicator -> book_proposal_generator -> END (/api/approve).
 */
function approveOutlineAndGenerateProposal(payload) {
  return callPythonApi_('/api/approve', 'post', {
    session_id: (payload && payload.session_id) ? String(payload.session_id) : null,
    topic: String((payload && payload.topic) || ''),
    target_audience: String((payload && payload.target_audience) || ''),
    outline_md: String((payload && payload.outline_md) || ''),
    is_approved: true
  });
}

/**
 * 서버 ./outputs/ 파일(outline.md, book_proposal.md) 조회 (/api/outputs/{filename}).
 */
function fetchOutputMarkdown(filename) {
  var safeName = (filename === 'outline.md' || filename === 'book_proposal.md') ? filename : '';
  if (!safeName) {
    return { status: 'error', message: '유효하지 않은 파일명입니다.' };
  }
  return callPythonApi_('/api/outputs/' + safeName, 'get', null);
}
