import {available,localBrief} from './ondevice.js'
const icons = {
  save: "M5 3h12l4 4v14H3V3h2zm2 0v6h9V3M7 21v-8h10v8",
  star: "M10 3l2.5 6.5L19 12l-6.5 2.5L10 21l-2.5-6.5L1 12l6.5-2.5L10 3ZM20 2v5m-2.5-2.5h5",
  back: "M19 12H5m6 6-6-6 6-6",
  print: "M6 8V3h12v5M6 17H3V8h18v9h-3M6 14h12v7H6zM17 11h1",
  download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 6 6",
  open: "M14 3h7v7M21 3 11 13M9 5H4v15h15v-5",
  check: "M4 12l5 5L20 6",
  flag: "M5 21V4c5-4 9 4 15 0v11c-6 4-10-4-15 0",
  doc: "M14 2H5v20h14V7l-5-5ZM14 2v6h5M9 12h6m-6 4h4",
  next: "m9 6 6 6-6 6",
  prev: "m15 6-6 6 6 6"
};
function svg(icon) {
  return `<svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[icon]}"/></svg>`;
}

// PDF contents, filenames and reviewer notes are all untrusted.
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
function cell(input) {
  const text = String(input ?? "");
  const safe = /^[\s\u0000-\u001f]*[=+@\-＝＋＠－]/u.test(text) ? "'" + text : text;
  return '"' + safe.replaceAll('"', '""') + '"';
}
function exportCSV(items, names, warnings) {
  const rows = [["Category","Requirement","Status","Value","Evidence","File","Page",
    "Prior evidence","Prior file","Prior page","Reviewed","Flagged","Reviewer notes","Analysis warnings"]];
  items.forEach(({category,title,status,value,text,doc,page,previous,done,flag,note}, index) => {
    rows.push([category,title,status,value,text,names[doc],page,previous?.text,
      previous ? names[previous.doc] : "",previous?.page,done ? "Yes":"No",
      flag ? "Yes":"No",note,index === 0 ? warnings.join("\n") : ""]);
  });
  const csv = rows.map(row => row.map(cell).join(",")).join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["\uFEFF", csv], {type:"text/csv;charset=utf-8"}));
  a.download = "tender-review-" + new Date().toISOString().slice(0, 10) + ".csv";
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}

export function renderReview(root, result, files, onClose, workspace = {}) {
  // Start with changed requirements so reviewers can compare documents immediately.
  function priority(x) {
    if (x.status === "Changed") return 0;
    if (x.doc > 0) return 1;
    if (x.value && x.category === "Dates") return 2;
    if (x.value) return 3;
    return x.status === "Review" ? 4 : 5;
  }
  // Preserve the API's record order for statement references and future saves.
  const original = result.items.map(item => ({...item, done:!!item.done,
    flag:item.flag ?? item.status === "Review", note:item.note ?? "", comments:[...(item.comments || [])]}));
  const items = [...original].sort((a,b) => priority(a) - priority(b));
  items.forEach((x,i) => { x.i = i; });
  const warnings = result.warnings || [];
  const names = files.map(file => file.name);
  const urls = files.map(file => file instanceof Blob ? URL.createObjectURL(file) : null);
  const drafts = new Map();
  let saved = !!workspace.saved, version = 0, writing = false;
  const filters = {
    "All": () => true,
    "Amendments": x => x.doc > 0,
    "Key figures": x => !!x.value,
    "To review": x => !x.done,
    "Flagged": x => x.flag,
    "Reviewed": x => x.done,
  };
  let active = "All", selected = 0, visible = items, dirty = false;
  const $ = selector => root.querySelector(selector);
  const file = x => {
    const page = Number(x.page) || 1;
    const label = `${esc(names[x.doc])} · p. ${page}`;
    return urls[x.doc] ? `<a href="${urls[x.doc]}#page=${page}" target="_blank" rel="noopener noreferrer">${label} ${svg("open")}</a>` : label;
  };
  function evidence(x, label) {
    return `<section class="rv-evidence"><div><strong>${label}</strong>${file(x)}</div>
      <blockquote>${esc(x.text)}</blockquote></section>`;
  }
  function badge(x) {
    if (x.status === "Original") return "";
    return `<span class="rv-badge" data-status="${esc(x.status)}">${x.status === "Review" ? "Verify" : esc(x.status)}</span>`;
  }
  root.innerHTML = `<div class="rv">
    <div class="rv-top">
      <div><button class="rv-back" data-action="close">${svg("back")} New analysis</button>
        <h1 tabindex="-1">Tender review</h1>
        <p class="rv-filename">${svg("doc")} <span>${esc(names[0])}</span>
          ${names.length > 1 ? ` + ${names.length-1} amendment${names.length>2?"s":""}` : ""}</p>
      </div>
      ${items.length ? `<div class="rv-actions"><button data-action="print">${svg("print")} Print</button>
        <button data-action="export">${svg("download")} Export CSV</button>
        <button data-action="save" class="rv-primary">${svg("save")} Save review</button></div>` : ""}
    </div>
    <p class="rv-feedback" role="status"></p>
    ${items.length ? `<details class="rv-ai">
      <summary>${svg("star")} AI brief &amp; questions <span>English · हिन्दी</span></summary>
      <form>
        <p>Ask about the extracted findings or leave the question blank for a risk summary and next steps.</p>
        <div class="rv-prompt">
          <select aria-label="Answer language"><option value="en">English</option><option value="hi">हिन्दी</option></select>
          <input type="text" aria-label="Question about the findings" placeholder="What changed in the latest amendment?" maxlength="500">
          <div class="rv-actions"><button type="submit" class="rv-primary">Generate brief</button></div>
        </div>
        <label class="rv-device" hidden><input type="checkbox"><span>Use browser AI</span></label>
        <label class="rv-cloud"><input type="checkbox" required> I authorise sending tender excerpts and my question to Groq or Vercel AI Gateway (Google) for this analysis.</label>
        <p class="rv-ai-msg" role="status"></p>
      </form>
      <section class="rv-answer" aria-live="polite"></section>
    </details>` : ""}
    ${warnings.length ? `<details class="rv-warning" open><summary>${warnings.length} analysis warning${warnings.length>1?"s":""}</summary><ul>${warnings.map(w=>`<li>${esc(w)}</li>`).join("")}</ul></details>` : ""}
    ${items.length ? `<div class="rv-work">
      <div class="rv-toolbar"><div class="rv-tabs" role="group" aria-label="Filter requirements"></div>
      <div class="rv-controls">
        <label>${svg("search")}<input aria-label="Search findings" type="search" placeholder="Search findings"></label>
        <select aria-label="Filter by category"><option value="">All categories</option>
          ${[...new Set(items.map(x=>x.category))].sort().map(c=>`<option>${esc(c)}</option>`).join("")}
        </select>
      </div></div>
      <div class="rv-layout">
        <div class="rv-aside"><div class="rv-count" aria-live="polite"></div>
        <div class="rv-list" role="group" aria-label="Findings"></div></div>
        <article class="rv-detail" aria-label="Selected requirement"></article>
      </div></div>
      <p class="rv-foot">Check findings against the original documents. Save edits before leaving. Print and CSV include all findings and notes, even when filtered.</p>
      <div class="rv-print"></div>` : '<p class="rv-empty">No requirements detected. Review the documents manually or try a different text-based PDF.</p>'}
    </div>`;

  function detail() {
    const x = items[selected];
    const index = visible.indexOf(x);
    $(".rv-detail").innerHTML = x ? `
      <div class="rv-line"><span>${esc(x.category)} ${badge(x)}</span>
        <div class="rv-nav"><small>${index+1} / ${visible.length}</small>
        <button aria-label="Previous finding" data-action="prev" ${index===0?"disabled":""}>${svg("prev")}</button>
        <button aria-label="Next finding" data-action="next" ${index===visible.length-1?"disabled":""}>${svg("next")}</button></div></div>
      <h2 tabindex="-1">${esc(x.title)}</h2>
      ${x.value && x.value !== x.title && x.value !== x.text ? `<p class="rv-value">${esc(x.value)}</p>`:""}
      ${x.previous ? evidence(x.previous, "Previous wording"):""}
      ${evidence(x, x.previous ? "Revised wording" : "Source text")}
      <label class="rv-notes">Reviewer notes
        <textarea rows="2" maxlength="5000" placeholder="Add a clarification, next step or owner…"></textarea>
      </label>
      <div class="rv-actions"><button aria-pressed="${x.flag}" data-action="flag">${svg("flag")} ${x.flag?"Flagged":"Flag"}</button>
        <button aria-pressed="${x.done}" data-action="done" class="rv-primary">${svg("check")} ${x.done?"Reviewed":"Mark reviewed"}</button>
      </div>
      ${saved ? `<section class="rv-thread">
        <h3>Discussion · ${x.comments.length}</h3>
        ${x.comments.map(c => `<div><strong>${esc(c.author)}</strong> <time>${esc(new Date(c.created).toLocaleString())}</time><p>${esc(c.text)}</p></div>`).join("")}
        <form class="rv-actions">
          <textarea required rows="2" aria-label="Comment on this finding" placeholder="Discuss this finding with reviewers…" maxlength="1000">${esc(drafts.get(x.id))}</textarea>
          <span role="status"></span>
          <button type="submit" ${writing ? "disabled" : ""}>Post comment</button>
        </form></section>` : '<p class="rv-invite">Save this review to discuss individual findings with your team.</p>'}` : '<p class="rv-empty">No matching findings. Try a different filter.</p>';
    if (x) $(".rv-notes textarea").value = x.note;
  }
  function update({reveal=false, reset=false} = {}) {
    if (!items.length) return;
    const query = $(".rv-controls input").value.trim().toLowerCase();
    const category = $(".rv-controls select").value;
    const matches = items.filter(x =>
      (!category || category === x.category) &&
      (!query || [x.title,x.text,x.value,x.previous?.text,x.note,names[x.doc]].join(" ").toLowerCase().includes(query)));
    const oldIndex = visible.indexOf(items[selected]);
    visible = matches.filter(filters[active]);
    if (reset || !visible.includes(items[selected])) {
      selected = visible[reset ? 0 : Math.max(0,Math.min(oldIndex,visible.length-1))]?.i ?? -1;
    }
    $(".rv-tabs").innerHTML = Object.entries(filters).map(([key,test]) =>
      `<button data-tab="${key}" aria-pressed="${key===active}">${key} <span>${matches.filter(test).length}</span></button>`
    ).join("");
    $(".rv-count").textContent = `${visible.length} of ${items.length} findings · ${items.filter(x=>x.done).length} reviewed`;
    $(".rv-list").innerHTML = visible.map(x => `
      <button data-index="${x.i}" aria-current="${x.i === selected}">
        <span class="rv-meta">${esc(x.category)} · p. ${Number(x.page)} ${badge(x)}
          ${x.flag ? '<i aria-label="Flagged">'+svg("flag")+'</i>' : ""}
          ${x.done ? '<b aria-label="Reviewed">'+svg("check")+'</b>' : ""}
        </span>
        <strong>${esc(x.title)}</strong><span class="rv-snippet">${esc(x.value || x.text)}</span>
      </button>`).join("");
    detail();
    const list = $(".rv-list");
    const current = list.querySelector('[aria-current="true"]');
    if (reset) list.scrollTop = 0;
    if (current && reveal) {
      const offset = current.offsetTop;
      if (offset < list.scrollTop || offset+current.offsetHeight > list.scrollTop+list.clientHeight)
        list.scrollTop = offset;
    }
  }
  function printRows() {
    if (!items.length) return;
    $(".rv-print").innerHTML = items.map(x => `<section>
      <h2>${esc(x.title)} · ${esc(x.status)}</h2>
      <p>${esc(x.category)} · ${x.done?"Reviewed":"Pending"}${x.flag?" · Flagged":""}</p>
      ${x.previous ? evidence(x.previous, "Previous wording"):""}
      ${evidence(x, "Source text")}
      ${x.note ? `<p>Notes · ${esc(x.note)}</p>` : ""}
      </section>`).join("");
  }
  function changed() {
    dirty = true;
    version++;
    $(".rv-feedback").textContent = "Unsaved changes";
  }
  function isDirty() { return dirty || drafts.size > 0 || writing; }
  function beforeUnload(e) {
    if (isDirty()) { e.preventDefault(); e.returnValue = true; }
  }
  const controller = new AbortController();
  const options = {signal:controller.signal};
  function cleanup() {
    controller.abort();
    urls.forEach(url => { if (url) URL.revokeObjectURL(url); });
  }
  cleanup.isDirty = isDirty;
  cleanup.authChanged = () => {
    if (!items.length || controller.signal.aborted) return;
    const q = $(".rv-prompt input");
    const submit = $(".rv-prompt button");
    submit.textContent = !workspace.user ? "Sign in to ask" : q.value.trim() ? "Ask question" : "Generate brief";
    submit.formNoValidate = !workspace.user;
    $('[data-action="save"]').innerHTML = svg("save") + (!workspace.user ? " Sign in to save" : saved ? " Save changes" : " Save review");
  };
  function showAnswer(response, language) {
    const section = (title, entries) => {
      if (!entries?.length) return "";
      const rows = entries.map(entry => {
        const links = [...new Set(entry.refs || [])].map(ref => {
          const x = Number.isInteger(ref) && original[ref - 1];
          if (!x) return "";
          return `<button type="button" data-source="${x.i}" title="${esc(x.title)}">${x.doc ? "A" + Number(x.doc) : "Tender"} · p. ${Number(x.page)} ${svg("open")}</button>`;
        });
        return `<li>${esc(entry.text)} ${links.join(" ")}</li>`;
      });
      return `<section><h3>${title}</h3><ul>${rows.join("")}</ul></section>`;
    };
    const hindi = language === "hi";
    $(".rv-answer").innerHTML = `
      <strong>${response.mode === "ai" ? "AI analysis" : "Local analysis"}</strong>
      <div lang="${language}"><p>${esc(response.summary)}</p>
      ${response.summaryRefs?.length ? section(hindi ? "स्रोत" : "Sources", [{text:"",refs:response.summaryRefs}]) : ""}
      <div class="rv-columns">${section(hindi ? "जोखिम" : "Risks", response.risks)}
      ${section(hindi ? "अगले कदम" : "Next steps", response.actions)}</div></div>
      <small>${esc(response.notice)} Verify the analysis against the cited evidence before acting.</small>`;
  }
  async function updateDevice() {
    const label=$(".rv-device")
    if (!label) return
    const lang=$(".rv-prompt select").value
    const state=await available(lang)
    if (controller.signal.aborted || lang!==$(".rv-prompt select").value) return
    label.hidden=state==="unavailable"
    label.querySelector("span").textContent=state==="available" ? "Use browser AI on this device" : "Use browser AI on this device (may download a large model)"
    label.querySelector("input").checked=false
    $(".rv-cloud").hidden=false
    $(".rv-cloud input").required=true
  }
  updateDevice()
  root.addEventListener("change", e=>{
    if(e.target.matches(".rv-prompt select")) updateDevice()
    if(e.target.matches(".rv-device input")){
      $(".rv-cloud").hidden=e.target.checked
      $(".rv-cloud input").required=!e.target.checked
      $(".rv-cloud input").checked=false
    }
  },options)
  async function ask(form) {
    if (!workspace.user) return workspace.onLogin?.();
    if (!form.reportValidity()) return;
    const message = $(".rv-ai-msg");
    const question = $(".rv-prompt input").value.trim();
    const lang = $(".rv-prompt select").value;
    const inputs = form.querySelectorAll("button, input, select");
    inputs.forEach(control => control.disabled = true);
    message.textContent = "Reviewing evidence…";
    $(".rv-answer").replaceChildren();
    try {
      const response = $(".rv-device input").checked
        ? await localBrief(original,lang,question,controller.signal, text=>message.textContent=text)
        : await workspace.ai(lang, question);
      if (controller.signal.aborted) return;
      showAnswer(response, lang);
      message.textContent = "";
    } catch (error) {
      message.textContent = error.message || "Analysis failed. Please retry.";
    } finally {
      form.querySelector(".rv-cloud input").checked = false;
      inputs.forEach(control => control.disabled = false);
    }
  }
  async function persist(comment = null) {
    if (!workspace.user) return workspace.onLogin?.();
    if (writing) return;
    const feedback = $(".rv-feedback");
    const x = items[selected];
    const startVersion = version;
    const text = comment?.querySelector("textarea").value.trim();
    if (comment && !text) {
      comment.querySelector("span").textContent = "Enter a comment.";
      return;
    }
    writing = true;
    const button = $('[data-action="save"]');
    button.disabled = true;
    if (comment) {
      comment.querySelector("span").textContent = "Posting…";
      comment.querySelector("button").disabled = true;
      comment.querySelector("textarea").disabled = true;
    } else feedback.textContent = "Saving…";
    try {
      if (comment) {
        const posted = await workspace.onComment(x.id, text);
        if (controller.signal.aborted) return;
        if (!posted) throw Error("Comment could not be posted.");
        x.comments.push(posted);
        if (drafts.get(x.id)?.trim() === text) drafts.delete(x.id);
      } else {
        const accepted = await workspace.onSave(original.map(({i, ...row}) => row));
        if (controller.signal.aborted) return;
        if (accepted) {
          saved = true;
          dirty = startVersion !== version;
        }
        feedback.textContent = dirty ? "Unsaved changes" : accepted ? "Review saved" : "";
      }
    } catch (error) {
      const msg = error.message || "Could not save. Please retry.";
      if (comment?.isConnected) comment.querySelector("span").textContent = msg;
      else feedback.textContent = msg;
      return;
    } finally {
      writing = false;
      button.disabled = false;
      if (!controller.signal.aborted) {
        cleanup.authChanged();
        const thread = $(".rv-thread form");
        if (thread) {
          thread.querySelector("button").disabled = false;
          thread.querySelector("textarea").disabled = false;
        }
      }
    }
    if (!controller.signal.aborted && (!comment || x === items[selected])) detail();
  }
  root.addEventListener("submit", e => {
    e.preventDefault();
    if (e.target.matches(".rv-ai form")) ask(e.target);
    else if (e.target.matches(".rv-thread form")) persist(e.target);
  }, options);
  window.addEventListener("beforeunload", beforeUnload, options);
  window.addEventListener("beforeprint", printRows, options);
  window.addEventListener("afterprint", () => $(".rv-print")?.replaceChildren(), options);
  root.addEventListener("input", e => {
    if (e.target.matches(".rv-notes textarea")) {
      items[selected].note = e.target.value;
      changed();
    } else if (e.target.matches(".rv-thread textarea")) {
      const id = items[selected].id;
      if (e.target.value.trim()) drafts.set(id, e.target.value);
      else drafts.delete(id);
    } else if (e.target.matches(".rv-prompt input")) cleanup.authChanged();
    else if (e.target.matches(".rv-controls input, .rv-controls select")) update({reset:true});
  }, options);
  root.addEventListener("click", e => {
    const button = e.target.closest(".rv button");
    if (!button) return;
    const {action,tab,index,source} = button.dataset;
    if (action === "close") {
      if (isDirty() && !confirm("Leave this review? Unsaved changes and comment drafts will be lost.")) return;
      cleanup();
      onClose();
      return;
    }
    if (action === "save") return persist();
    if (source !== undefined) {
      active = "All";
      $(".rv-controls select").value = $(".rv-controls input").value = "";
      selected = Number(source);
      update({reveal:true});
      $(".rv-detail h2").focus({preventScroll:true});
      $(".rv-detail").scrollIntoView({block:"start"});
      return;
    }
    if (action === "export") return exportCSV(items, names, warnings);
    if (action === "print") return window.print();
    if (tab) {
      active = tab;
      update({reset:true});
      $('.rv-tabs [aria-pressed="true"]').focus({preventScroll:true});
      return;
    }
    const x = items[selected];
    if (index !== undefined) selected = Number(index);
    else if (action === "next" || action === "prev")
      selected = visible[visible.indexOf(x)+(action === "next" ? 1 : -1)].i;
    else if (action === "flag" || action === "done") {
      x[action] = !x[action];
      changed();
    } else return;
    update({reveal:true});
    const same = x === items[selected];
    const focus = (same && action && $(`[data-action="${action}"]`)) || $(".rv-detail h2") || $('.rv-tabs [aria-pressed="true"]');
    focus.focus({preventScroll:true});
    const panel = $(".rv-detail");
    if (!same && (panel.getBoundingClientRect().top < 72 || matchMedia("(max-width: 740px)").matches))
      panel.scrollIntoView({block:"start"});
  }, options);
  cleanup.authChanged();
  update();
  $(".rv h1").focus({preventScroll:true});
  return cleanup;
}
