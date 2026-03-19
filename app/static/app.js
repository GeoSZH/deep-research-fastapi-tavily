const runButton = document.getElementById("run-button");
const questionInput = document.getElementById("question");
const statusNode = document.getElementById("status");
const answerNode = document.getElementById("answer");
const timelineNode = document.getElementById("timeline");
const sourcesNode = document.getElementById("sources");
let currentTimeline = [];
let currentSources = [];
let currentAnswer = "";

function escapeHtml(value) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function renderMarkdown(text) {
  if (window.marked && window.DOMPurify) {
    marked.setOptions({
      breaks: true,
      gfm: true,
    });
    const html = marked.parse(text || "");
    return DOMPurify.sanitize(html);
  }

  const escaped = escapeHtml(text || "");
  return escaped.replace(/\n/g, "<br />");
}

function setLoadingState(loading) {
  runButton.disabled = loading;
  statusNode.textContent = loading ? "研究中..." : "完成";
}

function renderAnswer(text) {
  answerNode.innerHTML = renderMarkdown(text);
}

function appendTimeline(entry) {
  currentTimeline = [...currentTimeline, entry];
  renderTimeline(currentTimeline);
}

function replaceSources(items) {
  currentSources = items;
  renderSources(currentSources);
}

function renderTimeline(items) {
  if (!items.length) {
    timelineNode.className = "timeline empty";
    timelineNode.textContent = "还没有执行记录。";
    return;
  }

  timelineNode.className = "timeline";
  timelineNode.innerHTML = items
    .map(
      (item) => `
        <article class="timeline-item">
          <div class="timeline-type">${escapeHtml(item.type)}</div>
          <h3>${escapeHtml(item.title)}</h3>
          <p>${escapeHtml(item.detail)}</p>
        </article>
      `,
    )
    .join("");
}

function renderSources(items) {
  if (!items.length) {
    sourcesNode.className = "sources empty";
    sourcesNode.textContent = "还没有来源。";
    return;
  }

  sourcesNode.className = "sources";
  sourcesNode.innerHTML = items
    .map(
      (item) => `
        <a class="source-item" href="${item.url}" target="_blank" rel="noreferrer">
          <span class="source-tool">${escapeHtml(item.tool)}</span>
          <strong>${escapeHtml(item.title)}</strong>
          <span>${escapeHtml(item.url)}</span>
        </a>
      `,
    )
    .join("");
}

async function runResearch() {
  const question = questionInput.value.trim();
  if (!question) {
    statusNode.textContent = "请输入研究问题";
    return;
  }

  setLoadingState(true);
  answerNode.className = "markdown-body";
  answerNode.innerHTML = "正在请求模型与工具链...";
  currentAnswer = "";
  currentTimeline = [];
  currentSources = [];
  renderTimeline(currentTimeline);
  renderSources(currentSources);

  try {
    const response = await fetch("/api/research/stream", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ question }),
    });

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }

    if (!response.body) {
      throw new Error("响应不支持流式读取");
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finished = false;

    while (!finished) {
      const { value, done } = await reader.read();
      finished = done;
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";

      for (const line of lines) {
        if (!line.trim()) continue;
        const payload = JSON.parse(line);

        if (payload.event === "status") {
          statusNode.textContent = payload.data.message;
        } else if (payload.event === "timeline") {
          appendTimeline(payload.data.entry);
        } else if (payload.event === "sources") {
          replaceSources(payload.data.items || []);
        } else if (payload.event === "final_start") {
          currentAnswer = "";
          renderAnswer(currentAnswer);
        } else if (payload.event === "final_delta") {
          currentAnswer += payload.data.text || "";
          renderAnswer(currentAnswer);
        } else if (payload.event === "final") {
          currentAnswer = payload.data.answer || currentAnswer;
          renderAnswer(currentAnswer);
        } else if (payload.event === "error") {
          throw new Error(payload.data.message || "流式研究失败");
        } else if (payload.event === "done") {
          statusNode.textContent = "完成";
        }
      }
    }
  } catch (error) {
    answerNode.innerHTML = `<p>请求失败：${escapeHtml(String(error))}</p>`;
    statusNode.textContent = "失败";
  } finally {
    if (statusNode.textContent !== "失败") {
      statusNode.textContent = "完成";
    }
    runButton.disabled = false;
  }
}

runButton.addEventListener("click", runResearch);
questionInput.addEventListener("keydown", (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
    runResearch();
  }
});
