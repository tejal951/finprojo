(function (global) {
  'use strict';

  function load() {
    var session = global.__FP_ADMIN_BOOT;
    return session && session.email && session.role ? session : null;
  }

  function authHeaders() {
    var match = document.cookie.match(/(?:^|; )csrftoken=([^;]*)/);
    return {
      'Content-Type': 'application/json',
      'X-CSRFToken': match ? decodeURIComponent(match[1]) : ''
    };
  }

  function clear() {
    global.__FP_ADMIN_BOOT = null;
  }

  global.FinPropAdminSession = {
    load: load,
    isValid: function (session) {
      return !!(session && session.email && session.role);
    },
    authHeaders: authHeaders,
    clear: clear,
    dashboardUrl: function () {
      return '/admin/dashboard.html';
    }
  };
})(window);
