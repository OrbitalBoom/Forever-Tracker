/* Dungeon planner: vanilla dungeons, Horde quests, Hunter/agility drops. */
(function () {
  "use strict";

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function qClass(q) { return "q-" + (q || "common"); }
  function itemLink(id, name, quality) {
    if (id == null) return esc(name || "");
    return '<a href="#item-' + id + '" data-item-id="' + id + '" class="item-name ' + qClass(quality) + '">' +
      esc(name || ("Item " + id)) + "</a>";
  }
  function pack() { return window.WOW_DUNGEON_PLANNER || { dungeons: [] }; }
  function char() {
    try {
      var a = window.ForeverApp;
      var st = a && a.getState && a.getState();
      return (st && st.character) || {};
    } catch (e) { return {}; }
  }
  function fits(d, level) {
    if (level == null || isNaN(level)) return false;
    return level >= d.levelMin && level <= d.levelMax;
  }
  function soon(d, level) {
    if (level == null || isNaN(level)) return false;
    return level < d.levelMin && d.levelMin - level <= 2;
  }
  function classicNote(statSource) {
    if (statSource === "classic-db" || statSource === "wowhead-classic") return true;
    return false;
  }

  function render() {
    var root = document.getElementById("dungeonPlannerRoot");
    if (!root) return;
    var data = pack();
    var c = char();
    var level = Number(c.level) || 0;
    var filter = (root.getAttribute("data-filter") || "fits");
    if (!level && filter === "fits") filter = "all";
    var list = (data.dungeons || []).slice();
    if (filter === "fits") list = list.filter(function (d) { return fits(d, level) || soon(d, level); });
    else if (filter === "horde") list = list.filter(function (d) { return d.faction !== "Alliance"; });

    var html = "";
    html += '<div class="dp-status">';
    if (level) {
      html += '<span class="dp-chip">' + esc((c.race || "") + " " + (c.class || "") + " · level " + level) + "</span>";
    } else {
      html += '<span class="dp-chip">Set your level on the Character tab to highlight what fits</span>';
    }
    html += '<span class="dp-chip dp-chip-forever" title="' + esc((data.resets && data.resets.note) || "") + '">Resets 5/hour</span>';
    html += "</div>";
    html += '<div class="dp-filters" role="tablist">';
    [["fits", "Fits your level"], ["horde", "Horde-ok"], ["all", "All"]].forEach(function (row) {
      html += '<button type="button" class="dp-filter' + (filter === row[0] ? " is-on" : "") + '" data-dp-filter="' + row[0] + '"' +
        (row[0] === "fits" && !level ? " disabled" : "") + ">" + esc(row[1]) + "</button>";
    });
    html += "</div>";
    html += '<details class="dp-howto"><summary>Sources and Forever notes</summary><ul class="dp-howto-list">';
    (data.sources || []).forEach(function (s) { html += "<li>" + esc(s) + "</li>"; });
    (data.omissions || []).forEach(function (s) { html += "<li>" + esc(s) + "</li>"; });
    html += "</ul></details>";

    if (!list.length) {
      html += '<p class="muted">No dungeons in this filter.</p>';
      root.innerHTML = html;
      bind(root);
      return;
    }

    list.forEach(function (d) {
      var isFit = fits(d, level);
      var isSoon = soon(d, level);
      html += '<article class="dp-card' + (isFit ? " is-fit" : "") + (isSoon ? " is-soon" : "") + '">';
      html += "<header class=\"dp-head\">";
      html += "<h3>" + esc(d.name) + "</h3>";
      html += '<div class="dp-chips">';
      html += '<span class="dp-chip">' + d.levelMin + "–" + d.levelMax + "</span>";
      html += '<span class="dp-chip">' + esc(d.zone) + "</span>";
      html += '<span class="dp-chip">' + d.players + " players</span>";
      if (d.faction === "Alliance") html += '<span class="dp-chip dp-chip-warn">Alliance-only instance</span>';
      else if (d.faction === "Horde") html += '<span class="dp-chip">Horde</span>';
      if (isFit) html += '<span class="dp-chip dp-chip-fit">Fits you</span>';
      else if (isSoon) html += '<span class="dp-chip dp-chip-soon">Soon</span>';
      if (d.resetFarm) html += '<span class="dp-chip dp-chip-forever" title="Already flagged on the Gold farms tab">Reset farm</span>';
      html += "</div></header>";

      var qn = (d.quests || []).length;
      var dn = (d.drops || []).length;
      html += '<details class="dp-exp"><summary>Horde quests <span class="dp-count">' + qn + "</span></summary>";
      if (!qn) {
        html += '<p class="muted">No Horde-relevant quests in NorgannonDB with this dungeon’s zone id. Left out rather than guessed.</p>';
      } else {
        html += '<ul class="dp-list">';
        d.quests.forEach(function (q) {
          html += "<li>";
          html += '<span class="dp-qname">' + esc(q.name) + "</span>";
          if (q.level) html += '<span class="dp-chip">Lvl ' + q.level + (q.minLevel ? " (min " + q.minLevel + ")" : "") + "</span>";
          if (q.starter) html += '<span class="dp-chip">' + esc(q.starter) + "</span>";
          if (q.faction === "both") html += '<span class="dp-chip">Both factions</span>';
          if (q.wingUnspecified) html += '<span class="dp-chip dp-chip-warn" title="' + esc((data.labels && data.labels.wingUnspecified) || "") + '">Wing not specified</span>';
          var rewards = q.rewards || (q.rewardIds || []).map(function (id) { return { id: id }; });
          rewards.forEach(function (r) {
            html += " " + itemLink(r.id, r.name, r.quality);
          });
          html += "</li>";
        });
        html += "</ul>";
      }
      html += "</details>";

      html += '<details class="dp-exp"><summary>Hunter / agility drops <span class="dp-count">' + dn + "</span></summary>";
      if (!dn) {
        html += '<p class="muted">No uncommon-or-better Hunter/agility drops in the site item data for this dungeon.</p>';
      } else {
        html += '<ul class="dp-list">';
        d.drops.forEach(function (it) {
          html += "<li>" + itemLink(it.id, it.name, it.quality);
          if (it.droppedBy) html += '<span class="dp-chip">' + esc(it.droppedBy) + "</span>";
          if (it.rate != null) html += '<span class="dp-chip">' + it.rate + "%</span>";
          if (it.quest) html += '<span class="dp-chip">Quest: ' + esc(it.quest) + "</span>";
          if (it.slot) html += '<span class="dp-chip">' + esc(it.slot) + "</span>";
          if (it.stats && it.stats.agi) html += '<span class="dp-chip">+' + it.stats.agi + " Agi</span>";
          if (it.wingUnspecified) html += '<span class="dp-chip dp-chip-warn" title="' + esc((data.labels && data.labels.wingUnspecified) || "") + '">Wing not specified</span>';
          if (classicNote(it.statSource)) {
            html += '<span class="dp-chip dp-chip-classic" title="' + esc((data.labels && data.labels.classic) || "From Classic data, may differ in Forever") + '">Classic data</span>';
          } else if (it.statSource === "forever-client-derived") {
            html += '<span class="dp-chip dp-chip-forever">Forever stats</span>';
          }
          html += "</li>";
        });
        html += "</ul>";
      }
      html += "</details></article>";
    });

    root.innerHTML = html;
    bind(root);
  }

  function bind(root) {
    if (root.getAttribute("data-bound")) return;
    root.setAttribute("data-bound", "1");
    root.addEventListener("click", function (ev) {
      var btn = ev.target.closest("[data-dp-filter]");
      if (!btn || btn.disabled) return;
      root.setAttribute("data-filter", btn.getAttribute("data-dp-filter"));
      render();
    });
  }

  window.DungeonPlanner = { render: render };
})();
