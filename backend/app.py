<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>VideoForge - Text to Video</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <style>
    .field { width:100%; background:#0f1022; border:1px solid #2b2d4a; border-radius:.75rem; padding:.7rem .9rem; color:#e5e7eb; }
    .field:focus { outline:2px solid #8b5cf6; }
    .btn { background:linear-gradient(90deg,#7c3aed,#db2777); border-radius:.75rem; padding:.8rem 1.2rem; font-weight:600; }
    .btn:disabled { opacity:.5; }
    .card { background:#16172e; border:1px solid #26284a; border-radius:1rem; padding:1.25rem; }
  </style>
</head>
<body class="bg-[#0b0c1b] text-gray-200 min-h-screen">
  <header class="border-b border-[#26284a] px-4 py-4 flex items-center justify-between">
    <h1 class="text-xl font-bold">🎬 Video<span class="text-violet-400">Forge</span></h1>
    <button id="passwordBtn" class="text-sm text-gray-400 underline">App password</button>
  </header>

  <main class="max-w-6xl mx-auto p-4 grid gap-4 lg:grid-cols-[360px_1fr]">
    <aside class="space-y-4">
      <section class="card space-y-3">
        <h2 class="font-semibold">1. Idea</h2>
        <textarea id="prompt" rows="4" class="field" placeholder="e.g. भारत के अंतरिक्ष मिशन की कहानी"></textarea>
        <label class="block text-sm">Length: <b id="minutesLabel">1</b> min
          <input id="minutes" type="range" min="1" max="30" value="1" class="w-full accent-violet-500">
        </label>
        <label class="block text-sm">Language
          <select id="language" class="field mt-1"><option value="hi">Hindi</option><option value="en">English</option></select>
        </label>
        <button id="scriptBtn" class="btn w-full">✨ Generate script</button>
      </section>

      <section class="card space-y-3">
        <h2 class="font-semibold">2. Voice & style</h2>
        <select id="engine" class="field">
          <option value="edge">Edge-TTS (free)</option>
          <option value="elevenlabs">ElevenLabs</option>
        </select>
        <select id="voice" class="field"></select>
        <label id="fallbackRow" class="hidden text-sm"><input id="fallback" type="checkbox" checked> Use Edge-TTS if ElevenLabs fails</label>
        <details id="cloneBox" class="hidden text-sm">
          <summary class="cursor-pointer text-violet-300">Clone a voice</summary>
          <div class="space-y-2 mt-2">
            <input id="cloneName" class="field" placeholder="Voice name">
            <input id="cloneFile" type="file" accept="audio/*" class="field">
            <label><input id="cloneConsent" type="checkbox"> This is my voice, or I have the speaker's permission</label>
            <button id="cloneBtn" class="btn w-full">Clone voice</button>
          </div>
        </details>
        <select id="aspect" class="field"><option value="16:9">16:9 YouTube</option><option value="9:16">9:16 Shorts / Reels</option></select>
        <label class="block text-sm">Background music (optional)
          <input id="music" type="file" accept="audio/*" class="field mt-1"></label>
        <label class="block text-sm">Music volume
          <input id="musicVolume" type="range" min="0" max="0.5" step="0.01" value="0.12" class="w-full accent-violet-500"></label>
      </section>
    </aside>

    <section class="space-y-4 min-w-0">
      <div id="notice" class="hidden card border-amber-600 text-amber-200 text-sm whitespace-pre-line"></div>
      <div id="statusCard" class="hidden card space-y-2">
        <p id="statusText"></p>
        <div class="h-2 bg-[#0f1022] rounded-full overflow-hidden"><div id="bar" class="h-2 bg-violet-500" style="width:0"></div></div>
        <button id="retryBtn" class="hidden btn">Retry / Resume</button>
      </div>
      <div id="result" class="hidden card space-y-3">
        <video id="player" controls playsinline class="w-full max-h-[70vh] rounded-xl bg-black"></video>
        <a id="download" class="btn inline-block">⬇ Download MP4</a>
      </div>
      <div id="editor" class="hidden card space-y-3">
        <h2 class="font-semibold">3. Review script: <span id="title"></span></h2>
        <p class="text-sm text-gray-400">Edit narration or the footage search words, then render.</p>
        <div id="scenes" class="space-y-3 max-h-[60vh] overflow-y-auto"></div>
        <button id="renderBtn" class="btn w-full">🎥 Render video</button>
      </div>
      <div id="empty" class="card text-center text-gray-400 py-16">Write an idea and generate a script to begin.</div>
      <p class="text-xs text-gray-500">Stock footage from <a class="underline" href="https://www.pexels.com">Pexels</a>. Check facts before publishing.</p>
    </section>
  </main>
  <script src="app.js"></script>
</body>
</html>
