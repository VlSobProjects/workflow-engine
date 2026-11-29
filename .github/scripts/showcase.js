// The published site's one script, copied to assets/showcase.js by pages_index.py.
// Every page is complete without it; it adds the playable run, the dialogs, the switches and the question card.
(function () {
  'use strict';
  var all = function (root, selector) { return Array.prototype.slice.call(root.querySelectorAll(selector)); };

  // What only works with scripts is written hidden and shown here.
  all(document, '[data-js]').forEach(function (el) { el.hidden = false; });

  // Dialogs: a tile is a link to the demonstration's page; with scripts it opens the preview instead.
  var canDialog = typeof HTMLDialogElement === 'function';
  all(document, '[data-open]').forEach(function (opener) {
    opener.addEventListener('click', function (event) {
      var dialog = document.getElementById(opener.getAttribute('data-open'));
      if (!dialog || !canDialog || event.metaKey || event.ctrlKey || event.shiftKey) return;
      event.preventDefault();
      dialog.showModal();
    });
  });
  all(document, 'dialog').forEach(function (dialog) {
    dialog.addEventListener('click', function (event) { if (event.target === dialog) dialog.close(); });
    all(dialog, '[data-close]').forEach(function (button) { button.addEventListener('click', function () { dialog.close(); }); });
  });

  // What every playable run registers, so that a switch can stop the one that plays.
  var stoppers = [];

  // Switches: a row of buttons, each showing one panel and hiding the others.
  all(document, '[data-switch]').forEach(function (group) {
    var buttons = all(group, '[data-show]');
    group.addEventListener('click', function (event) {
      var chosen = event.target.closest('[data-show]');
      if (!chosen) return;
      stoppers.forEach(function (halt) { halt(); });
      buttons.forEach(function (button) {
        var panel = document.getElementById(button.getAttribute('data-show'));
        button.setAttribute('aria-pressed', button === chosen ? 'true' : 'false');
        if (panel) panel.hidden = button !== chosen;
      });
    });
  });

  // The question of a waiting run: an answer shows the route the real run took for it.
  all(document, '[data-question]').forEach(function (card) {
    var show = function (state) {
      all(card, '[data-state]').forEach(function (el) { el.hidden = el.getAttribute('data-state') !== state; });
    };
    all(card, '[data-answer]').forEach(function (button) {
      button.addEventListener('click', function () { show(button.getAttribute('data-answer') || 'waiting'); });
    });
    all(card, '[data-field]').forEach(function (input) {
      var fill = function () {
        var value = input.value.trim() || 'someone';
        all(card, '[data-fill="' + input.getAttribute('data-field') + '"]').forEach(function (el) { el.textContent = value; });
      };
      input.addEventListener('input', fill);
      fill();
    });
  });

  // Copy the command.
  all(document, '[data-copy]').forEach(function (button) {
    button.addEventListener('click', function () {
      var source = document.getElementById(button.getAttribute('data-copy'));
      var done = function () { button.textContent = 'Copied'; };
      var select = function () {
        var range = document.createRange();
        range.selectNodeContents(source);
        var selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(source.textContent).then(done, select);
      else select();
    });
  });

  // The playable run. A step is [node, kind, ms, function, writes, model, prompt tokens, answer tokens, stage, outcome].
  var KIND = { c: 'code', m: 'a model', h: 'a person' };
  var ICON = { c: '#i-code', m: '#i-model', h: '#i-human' };
  var took = function (ms) { return ms >= 1000 ? (ms / 1000).toFixed(1) + ' s' : ms + ' ms'; };

  // One dialog serves every playable run of the page: it shows a step of the run that opened it last.
  var dialog = document.getElementById('dlg-step');
  var shown = null;
  if (dialog) {
    var move = function (by) {
      if (!shown) return;
      var index = Math.min(shown.steps.length - 1, Math.max(0, +dialog.getAttribute('data-index') + by));
      shown.go(index);
      shown.open(index);
    };
    dialog.querySelector('[data-step="previous"]').addEventListener('click', function () { move(-1); });
    dialog.querySelector('[data-step="next"]').addEventListener('click', function () { move(1); });
  }

  all(document, '[data-player]').forEach(function (root) {
    var source = root.querySelector('script[type="application/json"]');
    var data;
    try { data = JSON.parse(source.textContent); } catch (error) { return; }
    var steps = data.steps || [], texts = data.texts || {};
    if (!steps.length) return;
    var strip = root.querySelector('.strip'), cells = all(strip, 'button'), stages = all(root, '.stage, .steps > li');
    var report = root.getAttribute('data-report') || '';
    var who = root.querySelector('.who'), title = root.querySelector('[data-now="title"]'), sub = root.querySelector('[data-now="sub"]');
    var more = root.querySelector('[data-now="more"]'), play = root.querySelector('[data-play]'), scrub = root.querySelector('input[type=range]');
    var playIcon = play.querySelector('use'), playText = play.querySelector('span');
    var current = -1, timer = null;
    var say = function (index) { return texts[steps[index][0]] || steps[index][0]; };

    function go(index) {
      current = index;
      var step = steps[index];
      cells.forEach(function (cell, k) { cell.classList.toggle('cur', k === index); cell.classList.toggle('past', k < index); });
      strip.classList.add('playing');
      stages.forEach(function (stage, k) { stage.classList.toggle('on', k === step[8]); });
      who.className = 'who' + (step[1] === 'c' ? '' : ' ' + step[1]);
      who.querySelector('use').setAttribute('href', ICON[step[1]]);
      title.textContent = 'Step ' + (index + 1) + ' of ' + steps.length + ' · ' + say(index);
      sub.textContent = step[1] === 'm'
        ? [step[5], took(step[2]), step[6] + ' tokens in, ' + step[7] + ' out'].concat(step[9] ? [step[9]] : []).filter(Boolean).join(' · ')
        : step[1] === 'h' ? 'a person · answered after ' + took(step[2]) : 'code · ' + took(step[2]);
      more.hidden = !dialog || !canDialog;
      scrub.value = index;
    }
    function stop() {
      clearTimeout(timer);
      timer = null;
      playIcon.setAttribute('href', '#i-play');
      playText.textContent = current >= steps.length - 1 ? 'Replay' : 'Play';
    }
    function tick() {
      if (current >= steps.length - 1) { stop(); return; }
      go(current + 1);
      timer = setTimeout(tick, steps[current][1] === 'c' ? 130 : 1100);
    }
    function open(index) {
      if (!dialog || !canDialog) return;
      var step = steps[index];
      var link = dialog.querySelector('[data-step="report"]');
      shown = self;
      link.hidden = !report;
      if (report) link.setAttribute('href', report);
      var rows = [['Name in the graph', step[0], true], [step[1] === 'h' ? 'Answered after' : 'Took', took(step[2]), false]];
      if (step[1] === 'm') rows.push(['Model', step[5], true], ['Prompt', step[6] + ' tokens', false], ['Answer', step[7] + ' tokens', false]);
      else if (step[3]) rows.push(['Function', step[3], true]);
      if (step[9]) rows.push(['Outcome', step[9], false]);
      if (step[4].length) rows.push(['Wrote', step[4].join(', '), true]);
      dialog.setAttribute('data-index', index);
      dialog.querySelector('[data-step="title"]').textContent = 'Step ' + (index + 1) + ' of ' + steps.length;
      dialog.querySelector('[data-step="by"]').textContent = 'Done by ' + KIND[step[1]];
      dialog.querySelector('[data-step="what"]').textContent = say(index);
      var list = dialog.querySelector('[data-step="facts"]');
      list.textContent = '';
      rows.forEach(function (row) {
        if (!row[1]) return;
        var name = document.createElement('dt'), value = document.createElement('dd');
        name.textContent = row[0];
        value.textContent = row[1];
        if (row[2]) value.className = 'mono';
        list.appendChild(name);
        list.appendChild(value);
      });
      if (!dialog.open) dialog.showModal();
    }

    cells.forEach(function (cell, index) { cell.addEventListener('click', function () { stop(); go(index); open(index); }); });
    play.addEventListener('click', function () {
      if (timer) { stop(); return; }
      if (current >= steps.length - 1) current = -1;
      playIcon.setAttribute('href', '#i-pause');
      playText.textContent = 'Pause';
      tick();
    });
    scrub.addEventListener('input', function () { stop(); go(+scrub.value); });
    more.addEventListener('click', function () { open(current); });
    var self = { steps: steps, go: go, open: open };
    stoppers.push(function () { if (timer) stop(); });
  });
})();
