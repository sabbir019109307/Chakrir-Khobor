(() => {
  if (document.getElementById("ckAiRoot")) return;

  let language = "bn";
  try {
    language = localStorage.getItem("chakri-language") === "en" ? "en" : "bn";
  } catch (_) {}

  const translations = {
    en: {
      launcher: "AI assistant",
      title: "Chakrir Khobor AI",
      subtitle: "Bangladesh jobs and career help",
      welcome: "Hello! I can help you find jobs, understand circulars, prepare a CV and get ready for interviews. What would you like to know?",
      placeholder: "Write your question...",
      send: "Send",
      note: "AI answers can be wrong. Verify every job detail with the employer's official notice.",
      suggestions: ["Latest government jobs", "Private jobs", "How do I prepare a CV?"],
      waiting: "Thinking...",
      genericError: "The assistant could not reply. Please try again.",
      bindingError: "AI is not enabled yet. The site owner needs to add the Workers AI binding in Cloudflare Pages.",
      busyError: "The AI service is busy or its free daily limit has been reached. Please try again later.",
      rateError: "Too many questions were sent. Please try again in a few minutes.",
      sources: "Job sources",
      close: "Close AI assistant"
    },
    bn: {
      launcher: "AI সহকারী",
      title: "চাকরির খবর AI সহকারী",
      subtitle: "বাংলাদেশের চাকরি ও ক্যারিয়ার সহায়তা",
      welcome: "আসসালামু আলাইকুম! আমি চাকরি খোঁজা, নিয়োগ বিজ্ঞপ্তি বোঝা, CV তৈরি ও ইন্টারভিউ প্রস্তুতিতে সাহায্য করতে পারি। কী জানতে চান?",
      placeholder: "আপনার প্রশ্ন লিখুন...",
      send: "পাঠান",
      note: "AI-এর উত্তরে ভুল থাকতে পারে। আবেদন করার আগে নিয়োগদাতার মূল বিজ্ঞপ্তি যাচাই করুন।",
      suggestions: ["আজকের সরকারি চাকরি", "বেসরকারি চাকরি", "CV কীভাবে তৈরি করব?"],
      waiting: "উত্তর তৈরি হচ্ছে...",
      genericError: "এখন উত্তর দেওয়া যাচ্ছে না। আবার চেষ্টা করুন।",
      bindingError: "AI সংযোগ এখনো চালু হয়নি। Cloudflare Pages-এ Workers AI binding যোগ করতে হবে।",
      busyError: "AI সার্ভার ব্যস্ত অথবা আজকের বিনামূল্যের সীমা শেষ হয়েছে। পরে আবার চেষ্টা করুন।",
      rateError: "অনেক দ্রুত প্রশ্ন পাঠানো হয়েছে। কয়েক মিনিট পর আবার চেষ্টা করুন।",
      sources: "চাকরির সূত্র",
      close: "AI সহকারী বন্ধ করুন"
    }
  };
  let copy = translations[language];

  const root = document.createElement("div");
  root.id = "ckAiRoot";
  root.innerHTML =
    '<button class="ck-ai-launcher" id="ckAiLauncher" type="button" aria-expanded="false" aria-controls="ckAiPanel">' +
      '<span class="ck-ai-spark" aria-hidden="true">✦</span><span>' + copy.launcher + '</span>' +
    '</button>' +
    '<section class="ck-ai-panel" id="ckAiPanel" role="dialog" aria-label="' + copy.title + '" aria-modal="false" hidden>' +
      '<header class="ck-ai-header"><div class="ck-ai-heading"><strong>' + copy.title + '</strong><span>' + copy.subtitle + '</span></div>' +
      '<button class="ck-ai-close" id="ckAiClose" type="button" aria-label="' + copy.close + '">×</button></header>' +
      '<div class="ck-ai-messages" id="ckAiMessages" aria-live="polite" aria-relevant="additions text"></div>' +
      '<div class="ck-ai-suggestions" id="ckAiSuggestions"></div>' +
      '<form class="ck-ai-form" id="ckAiForm"><textarea class="ck-ai-input" id="ckAiInput" rows="1" maxlength="1200" aria-label="' + copy.placeholder + '" placeholder="' + copy.placeholder + '"></textarea>' +
      '<button class="ck-ai-send" id="ckAiSend" type="submit" aria-label="' + copy.send + '">➤</button></form>' +
      '<div class="ck-ai-note">' + copy.note + '</div>' +
    '</section>';

  document.body.appendChild(root);

  const launcher = root.querySelector("#ckAiLauncher");
  const panel = root.querySelector("#ckAiPanel");
  const closeButton = root.querySelector("#ckAiClose");
  const messageBox = root.querySelector("#ckAiMessages");
  const suggestions = root.querySelector("#ckAiSuggestions");
  const form = root.querySelector("#ckAiForm");
  const input = root.querySelector("#ckAiInput");
  const sendButton = root.querySelector("#ckAiSend");
  const conversation = [];
  let busy = false;

  function scrollToBottom() {
    messageBox.scrollTop = messageBox.scrollHeight;
  }

  function addMessage(role, text, sources) {
    const item = document.createElement("div");
    item.className = "ck-ai-message " + role;
    const bubble = document.createElement("div");
    bubble.className = "ck-ai-bubble";
    bubble.textContent = text;
    item.appendChild(bubble);

    if (Array.isArray(sources) && sources.length) {
      const sourceBox = document.createElement("div");
      sourceBox.className = "ck-ai-sources";
      const label = document.createElement("span");
      label.textContent = copy.sources + ":";
      label.style.fontSize = "11px";
      label.style.color = "#64766c";
      sourceBox.appendChild(label);
      sources.forEach((source) => {
        try {
          const url = new URL(source.url);
          if (url.protocol !== "https:") return;
          const link = document.createElement("a");
          link.href = url.href;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          link.textContent = [source.title, source.organization].filter(Boolean).join(" — ");
          sourceBox.appendChild(link);
        } catch (_) {}
      });
      if (sourceBox.querySelector("a")) item.appendChild(sourceBox);
    }

    messageBox.appendChild(item);
    scrollToBottom();
    return item;
  }

  function openPanel() {
    panel.hidden = false;
    launcher.setAttribute("aria-expanded", "true");
    input.focus();
    scrollToBottom();
  }

  function closePanel() {
    panel.hidden = true;
    launcher.setAttribute("aria-expanded", "false");
    launcher.focus();
  }

  function showSuggestions() {
    copy.suggestions.forEach((question) => {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "ck-ai-chip";
      chip.textContent = question;
      chip.addEventListener("click", () => sendQuestion(question));
      suggestions.appendChild(chip);
    });
  }

  let welcomeMessage = null;

  function applyLanguage(nextLanguage) {
    const next = nextLanguage === "en" ? "en" : "bn";
    if (next === language) return;
    language = next;
    copy = translations[language];

    launcher.querySelector("span:last-child").textContent = copy.launcher;
    panel.setAttribute("aria-label", copy.title);
    root.querySelector(".ck-ai-heading strong").textContent = copy.title;
    root.querySelector(".ck-ai-heading span").textContent = copy.subtitle;
    closeButton.setAttribute("aria-label", copy.close);
    input.setAttribute("aria-label", copy.placeholder);
    input.placeholder = copy.placeholder;
    sendButton.setAttribute("aria-label", copy.send);
    root.querySelector(".ck-ai-note").textContent = copy.note;
    messageBox.querySelectorAll(".ck-ai-sources > span").forEach((label) => {
      label.textContent = copy.sources + ":";
    });

    suggestions.replaceChildren();
    showSuggestions();
    if (welcomeMessage && conversation.length === 0) {
      const bubble = welcomeMessage.querySelector(".ck-ai-bubble");
      if (bubble) bubble.textContent = copy.welcome;
    }
  }

  new MutationObserver(() => {
    applyLanguage(document.documentElement.lang || "bn");
  }).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["lang"]
  });

  async function sendQuestion(value) {
    const question = String(value || "").trim();
    if (!question || busy) return;
    if (question.length > 1200) {
      addMessage("assistant", copy.genericError);
      return;
    }

    openPanel();
    suggestions.hidden = true;
    conversation.push({ role: "user", content: question });
    addMessage("user", question);
    input.value = "";
    busy = true;
    sendButton.disabled = true;
    input.disabled = true;
    const typing = document.createElement("div");
    typing.className = "ck-ai-typing";
    typing.textContent = copy.waiting;
    messageBox.appendChild(typing);
    scrollToBottom();

    try {
      const response = await fetch("/api/assistant", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ messages: conversation.slice(-8) })
      });
      const data = await response.json().catch(() => ({}));
      typing.remove();
      if (!response.ok) {
        if (language === "en") {
          if (data.code === "AI_BINDING_NOT_CONFIGURED") throw new Error(copy.bindingError);
          if (response.status === 429) throw new Error(copy.rateError);
          if (data.code === "AI_TEMPORARILY_UNAVAILABLE") throw new Error(copy.busyError);
        }
        throw new Error(data.error || copy.genericError);
      }
      const answer = String(data.answer || "").trim();
      if (!answer) throw new Error(copy.genericError);
      conversation.push({ role: "assistant", content: answer });
      addMessage("assistant", answer, data.sources);
      if (conversation.length > 10) conversation.splice(0, conversation.length - 10);
    } catch (error) {
      typing.remove();
      addMessage("assistant", error && error.message ? error.message : copy.genericError);
    } finally {
      busy = false;
      sendButton.disabled = false;
      input.disabled = false;
      input.focus();
    }
  }

  launcher.addEventListener("click", () => {
    if (panel.hidden) openPanel();
    else closePanel();
  });
  closeButton.addEventListener("click", closePanel);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    sendQuestion(input.value);
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      form.requestSubmit();
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !panel.hidden) closePanel();
  });

  welcomeMessage = addMessage("assistant", copy.welcome);
  showSuggestions();
})();