// BorsaMeclisi — SENG 481 final presentation (pptxgenjs, structured deck)
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa6");
const path = require("path");
const { applyTheme } = require(process.env.SKILL + "/scripts/apply_theme.js");

const IMG = process.env.IMG;
const OUT = process.env.OUT;

const THEME = {
  name: "BorsaMeclisi",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1B2430", lt1: "FFFFFF", dk2: "16302A", lt2: "F2F5F4",
    accent1: "2F6B5E", accent2: "2E7D4F", accent3: "B4443A",
    accent4: "3B6EA8", accent5: "B7791F", accent6: "5B6573",
    hlink: "2F6B5E", folHlink: "5B6573",
  },
};
const HEX = {
  ink: "1B2430", deep: "16302A", soft: "F2F5F4", accent: "2F6B5E", accentSoft: "E3EEEA",
  bull: "2E7D4F", bear: "B4443A", tech: "3B6EA8", macro: "B7791F", muted: "5B6573",
  rule: "D5DBE1", white: "FFFFFF", warnSoft: "FFF4DF", redSoft: "FBECEA", blueSoft: "EAF1F9",
  mint: "9FD3C2",
};

async function icon(name, color, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(
    React.createElement(fa[name], { color: "#" + color, size: String(size) }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  pres.title = "BorsaMeclisi – SENG 481 Final Presentation";
  pres.author = "Berkay Çevirici, Orhan Çardak, Berkay Avcıoğlu, Batuhan Hasanoğlu";
  pres.subject = "SENG 481 – Introduction to Generative AI";
  const C = pres.SchemeColor;

  // ---------- layouts ----------
  pres.defineSlideMaster({
    title: "CONTENT",
    background: { color: "FFFFFF" },
    objects: [
      { text: { text: "BorsaMeclisi · SENG 481", options: { x: 0.6, y: 7.0, w: 5, h: 0.3, fontSize: 10, color: HEX.muted, fontFace: "Calibri" } } },
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.4, w: 12.1, h: 0.85,
        fontFace: "Cambria", fontSize: 30, bold: true, color: HEX.ink, valign: "middle", margin: 0 }, text: "" } },
    ],
    slideNumber: { x: 12.2, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: HEX.muted, align: "right" },
  });
  pres.defineSlideMaster({
    title: "DARK",
    background: { color: HEX.deep },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 0.7, w: 11.7, h: 1.0,
        fontFace: "Cambria", fontSize: 40, bold: true, color: "FFFFFF", valign: "middle", margin: 0 }, text: "" } },
    ],
  });

  pres.defineSlideMaster({ title: "COVER", background: { color: HEX.deep }, objects: [] });
  const notes = (s, t) => s.addNotes(t);
  const txt = (s, text, o) => s.addText(text, Object.assign({ isTextBox: true, fontFace: "Calibri", color: HEX.ink, margin: 0 }, o));
  const card = (s, x, y, w, h, fill = HEX.soft, line = null, name = "card") =>
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: fill },
      line: line ? { color: line, width: 1 } : { type: "none" }, objectName: name });
  const circleIcon = async (s, ic, x, y, d, bg, fg = "FFFFFF") => {
    s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: bg }, line: { type: "none" } });
    const pad = d * 0.26;
    s.addImage({ data: await icon(ic, fg), x: x + pad, y: y + pad, w: d - 2 * pad, h: d - 2 * pad });
  };
  const arrow = (s, x1, y1, x2, y2, color = HEX.muted, w = 1.25) => {
    const flipH = x2 < x1, flipV = y2 < y1;
    s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1) || 0.001,
      h: Math.abs(y2 - y1) || 0.001, flipH, flipV, line: { color, width: w, endArrowType: "triangle" } });
  };
  const shot = (s, file, x, y, w) => {
    const h = w / 1.6;
    s.addShape(pres.shapes.RECTANGLE, { x: x - 0.02, y: y - 0.02, w: w + 0.04, h: h + 0.04, fill: { color: "FFFFFF" },
      line: { color: HEX.rule, width: 0.75 }, shadow: { type: "outer", color: "000000", opacity: 0.18, blur: 8, offset: 2, angle: 90 } });
    s.addImage({ path: path.join(IMG, file), x, y, w, h, altText: file });
    return h;
  };

  // ===== 1. Title =====
  pres.addSection({ title: "Introduction" });
  let s = pres.addSlide({ masterName: "COVER", sectionTitle: "Introduction" });
  txt(s, "SENG 481 – INTRODUCTION TO GENERATIVE AI · FINAL PROJECT", { x: 0.8, y: 0.8, w: 8, h: 0.35, fontSize: 13, bold: true, color: HEX.mint, charSpacing: 1 });
  txt(s, "BorsaMeclisi", { x: 0.8, y: 1.45, w: 7.5, h: 1.2, fontFace: "Cambria", fontSize: 60, bold: true, color: "FFFFFF" });
  txt(s, "A multi-agent generative AI platform for evidence-based stock research", { x: 0.8, y: 2.75, w: 6.8, h: 1.0, fontFace: "Cambria", fontSize: 22, color: "DCE8E4" });
  txt(s, [
    { text: "Berkay Çevirici", options: { breakLine: true } },
    { text: "Orhan Çardak", options: { breakLine: true } },
    { text: "Berkay Avcıoğlu", options: { breakLine: true } },
    { text: "Batuhan Hasanoğlu" },
  ], { x: 0.8, y: 4.45, w: 5, h: 1.6, fontSize: 18, color: "FFFFFF", paraSpaceAfter: 4 });
  txt(s, "December 2026", { x: 0.8, y: 6.5, w: 4, h: 0.35, fontSize: 13, color: HEX.mint });
  // assembly motif: moderator in the middle, four agents around
  const cx = 10.2, cy = 3.75;
  s.addShape(pres.shapes.OVAL, { x: cx - 2.05, y: cy - 2.05, w: 4.1, h: 4.1, fill: { type: "none" }, line: { color: "3E5F57", width: 1.25, dashType: "dash" } });
  await circleIcon(s, "FaGavel", cx - 0.6, cy - 0.6, 1.2, HEX.accent);
  const ring = [["FaArrowTrendUp", HEX.bull, 0, -2.05, "Bull"], ["FaArrowTrendDown", HEX.bear, 2.05, 0, "Bear"],
    ["FaChartLine", HEX.tech, 0, 2.05, "Technical"], ["FaEarthAmericas", HEX.macro, -2.05, 0, "Macro"]];
  for (const [ic, col, dx, dy, label] of ring) {
    await circleIcon(s, ic, cx + dx - 0.45, cy + dy - 0.45, 0.9, col);
  }
  txt(s, "Moderator", { x: cx - 1, y: cy + 0.68, w: 2, h: 0.3, fontSize: 12, color: HEX.mint, align: "center" });
  notes(s, "Introduce the team and the project. BorsaMeclisi means 'Stock Market Assembly': instead of one chatbot answer, four AI agents debate a stock and a moderator chairs the session. Most of our time today goes to the live demo.");

  // ===== 2. Problem =====
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Introduction" });
  s.addText("One chatbot answer is a weak basis for a stock decision", { placeholder: "title" });
  const probs = [
    ["FaScaleBalanced", HEX.bear, "One-sided", "A single model settles on one story and rarely makes the strongest counter-argument."],
    ["FaDatabase", HEX.macro, "Ungrounded", "Without fresh data it answers from training memory and can invent figures."],
    ["FaEyeSlash", HEX.tech, "Opaque", "The user cannot see which evidence supports the conclusion or how sure it is."],
  ];
  for (let i = 0; i < 3; i++) {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.6, 3.8, 3.3, HEX.soft, null, "problem-" + i);
    await circleIcon(s, probs[i][0], x + 0.35, 1.95, 0.85, probs[i][1]);
    txt(s, probs[i][2], { x: x + 0.35, y: 3.0, w: 3.1, h: 0.5, fontFace: "Cambria", fontSize: 22, bold: true });
    txt(s, probs[i][3], { x: x + 0.35, y: 3.55, w: 3.1, h: 1.2, fontSize: 15, color: HEX.muted, valign: "top" });
  }
  card(s, 0.6, 5.3, 12.1, 1.25, HEX.accent, null, "idea");
  txt(s, [
    { text: "Our idea  ", options: { bold: true, color: HEX.mint } },
    { text: "Turn the answer into a moderated debate between AI agents that all argue from the same verified, real-time data.", options: { color: "FFFFFF" } },
  ], { x: 0.95, y: 5.3, w: 11.4, h: 1.25, fontSize: 18, valign: "middle" });
  notes(s, "Many people now ask ChatGPT-style assistants about stocks. Three problems: the answer is one-sided, it is not grounded in current data, and it is opaque. Our goal was to see how prompt design and orchestration can fix these, not to build a trading bot.");

  // ===== 3. Solution overview =====
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Introduction" });
  s.addText("BorsaMeclisi: four agents debate, a moderator chairs", { placeholder: "title" });
  shot(s, "landing.png", 0.6, 1.6, 6.6);
  const steps3 = [
    ["1", "One shared snapshot", "Live prices, fundamentals, macro data and news are fetched once."],
    ["2", "Independent first round", "Bull, Bear, Technical and Macro argue in parallel, unaware of each other."],
    ["3", "Moderator", "Finds real contradictions and opens a second round only if needed."],
    ["4", "Research report", "Verdict, agreements, risks and a computed confidence score."],
  ];
  for (let i = 0; i < 4; i++) {
    const y = 1.6 + i * 1.12;
    s.addShape(pres.shapes.OVAL, { x: 7.65, y, w: 0.5, h: 0.5, fill: { color: HEX.accent }, line: { type: "none" } });
    txt(s, steps3[i][0], { x: 7.65, y, w: 0.5, h: 0.5, fontSize: 16, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
    txt(s, steps3[i][1], { x: 8.35, y: y - 0.03, w: 4.4, h: 0.4, fontSize: 17, bold: true });
    txt(s, steps3[i][2], { x: 8.35, y: y + 0.37, w: 4.4, h: 0.6, fontSize: 14, color: HEX.muted, valign: "top" });
  }
  txt(s, "NASDAQ stocks · web app + Telegram bot · educational, not investment advice", { x: 0.6, y: 6.25, w: 12.1, h: 0.4, fontSize: 13, italic: true, color: HEX.muted });
  notes(s, "This is the landing page. The user types a symbol, for example NVDA or AAPL. Behind the scenes: one data snapshot, four independent agents, a moderator, and a final report. The interface is in Turkish because our target users are Turkish investors.");

  // ===== 4. Architecture =====
  pres.addSection({ title: "How it works" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "How it works" });
  s.addText("Architecture: FastAPI + LangGraph backend, React client", { placeholder: "title" });
  const bx = (x, y, w, h, t, sub, fill = "FFFFFF", line = HEX.accent) => {
    card(s, x, y, w, h, fill, line, t);
    txt(s, t, { x, y: y + 0.12, w, h: 0.35, fontSize: 15, bold: true, align: "center" });
    if (sub) txt(s, sub, { x, y: y + 0.47, w, h: 0.3, fontSize: 12, color: HEX.muted, align: "center" });
  };
  txt(s, "CLIENTS", { x: 0.6, y: 1.45, w: 3, h: 0.3, fontSize: 11, bold: true, color: HEX.muted });
  bx(0.6, 1.8, 4.2, 0.85, "React web app", "Vite · TypeScript · Zustand · Tailwind", HEX.accentSoft);
  bx(8.5, 1.8, 4.2, 0.85, "Telegram bot", "ticker in chat, report out", HEX.accentSoft);
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y: 3.0, w: 12.1, h: 2.55, rectRadius: 0.1, fill: { color: "F8FAF9" }, line: { color: HEX.rule, width: 1 } });
  txt(s, "FASTAPI BACKEND", { x: 0.8, y: 3.05, w: 3, h: 0.3, fontSize: 11, bold: true, color: HEX.muted });
  bx(0.9, 3.4, 3.4, 0.85, "API + WebSocket", "sessions, event replay");
  bx(4.95, 3.4, 3.4, 0.85, "LangGraph debate graph", "agents · moderator · synthesis", HEX.accentSoft);
  bx(9.0, 3.4, 3.4, 0.85, "Telegram integration", "linking, rate limits");
  bx(0.9, 4.5, 3.4, 0.85, "Persistence", "SQLite (peewee)");
  bx(4.95, 4.5, 3.4, 0.85, "Data layer", "shared market snapshot");
  bx(9.0, 4.5, 3.4, 0.85, "LLM manager", "key pool · model fallback");
  txt(s, "EXTERNAL SERVICES", { x: 0.6, y: 5.75, w: 3, h: 0.3, fontSize: 11, bold: true, color: HEX.muted });
  const ext = ["Finnhub", "Yahoo Finance", "SEC EDGAR", "FRED", "NewsAPI", "Google Gemini"];
  for (let i = 0; i < 6; i++) {
    const x = 0.6 + i * 2.05;
    card(s, x, 6.1, 1.85, 0.55, i === 5 ? HEX.accentSoft : "FFFFFF", HEX.rule, ext[i]);
    txt(s, ext[i], { x, y: 6.1, w: 1.85, h: 0.55, fontSize: 13, bold: true, align: "center", valign: "middle" });
  }
  arrow(s, 2.6, 2.65, 2.6, 3.4); arrow(s, 10.7, 2.65, 10.7, 3.4);
  arrow(s, 4.3, 3.82, 4.95, 3.82); arrow(s, 9.0, 3.82, 8.35, 3.82);
  arrow(s, 2.6, 4.25, 2.6, 4.5); arrow(s, 6.65, 4.25, 6.65, 4.5); arrow(s, 8.35, 4.1, 9.0, 4.75);
  notes(s, "Two clients share one backend. The API and WebSocket layer keep a debate alive even if the browser reconnects. The LangGraph graph runs the agents. The data layer builds a single snapshot from five data providers, and the LLM manager talks to Google Gemini with a pool of keys and automatic fallback to other free models.");

  // ===== 5. LangGraph flow =====
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "How it works" });
  s.addText("LangGraph runs the debate as a state graph", { placeholder: "title" });
  const node = (x, y, w, h, t, sub, fill, line) => {
    card(s, x, y, w, h, fill, line, t);
    txt(s, t, { x, y: y + 0.1, w, h: 0.38, fontSize: 16, bold: true, align: "center" });
    if (sub) txt(s, sub, { x, y: y + 0.48, w, h: 0.32, fontSize: 12, color: HEX.muted, align: "center" });
  };
  node(0.6, 3.25, 2.1, 0.95, "Dispatch", "validate + snapshot", HEX.accentSoft, HEX.accent);
  const ag = [["Bull", HEX.bull], ["Bear", HEX.bear], ["Technical", HEX.tech], ["Macro", HEX.macro]];
  for (let i = 0; i < 4; i++) {
    const y = 1.55 + i * 1.2;
    node(3.5, y, 2.0, 0.85, ag[i][0], null, "FFFFFF", ag[i][1]);
    arrow(s, 2.7, 3.72, 3.5, y + 0.42);
    arrow(s, 5.5, y + 0.42, 6.3, 3.72);
  }
  txt(s, "Round 1: parallel and independent", { x: 3.2, y: 6.45, w: 2.6, h: 0.3, fontSize: 12, italic: true, color: HEX.muted, align: "center" });
  node(6.3, 3.25, 2.1, 0.95, "Moderator", "real contradictions?", HEX.accentSoft, HEX.accent);
  s.addShape(pres.shapes.DIAMOND, { x: 8.9, y: 3.2, w: 1.1, h: 1.05, fill: { color: "FFFFFF" }, line: { color: HEX.accent, width: 1.25 } });
  txt(s, "debate?", { x: 8.9, y: 3.2, w: 1.1, h: 1.05, fontSize: 12, bold: true, align: "center", valign: "middle" });
  arrow(s, 8.4, 3.72, 8.9, 3.72);
  node(10.6, 1.9, 2.1, 0.95, "Round 2", "involved agents only", "FFFFFF", HEX.accent);
  node(10.6, 4.6, 2.1, 0.95, "Synthesis", "verdict + report", HEX.accentSoft, HEX.accent);
  arrow(s, 9.45, 3.2, 10.6, 2.4); arrow(s, 9.45, 4.25, 10.6, 5.05); arrow(s, 11.65, 2.85, 11.65, 4.6);
  txt(s, "yes", { x: 9.85, y: 2.5, w: 0.5, h: 0.3, fontSize: 12, italic: true, color: HEX.muted });
  txt(s, "no", { x: 9.85, y: 4.75, w: 0.5, h: 0.3, fontSize: 12, italic: true, color: HEX.muted });
  card(s, 6.1, 1.55, 2.5, 0.7, HEX.warnSoft, HEX.macro, "objection");
  txt(s, "User objection", { x: 6.1, y: 1.55, w: 2.5, h: 0.7, fontSize: 15, bold: true, align: "center", valign: "middle" });
  arrow(s, 7.35, 2.25, 7.35, 3.25, HEX.macro);
  txt(s, "sent live over WebSocket; moderator and synthesis must answer it", { x: 6.0, y: 4.45, w: 2.7, h: 0.8, fontSize: 12, italic: true, color: HEX.macro, align: "center" });
  notes(s, "Each box is a LangGraph node and they share one typed state. Round 1 runs in parallel so no agent is anchored by another's opinion. A conditional edge decides between round 2 and synthesis. The user can object at any moment; the objection goes into the state and both the moderator and the synthesis prompt must address it.");

  // ===== 6. Agents =====
  pres.addSection({ title: "Agents and prompts" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Agents and prompts" });
  s.addText("One model, four personas: prompt, tools, temperature", { placeholder: "title" });
  const agents = [
    ["FaArrowTrendUp", HEX.bull, "Bull", "“Peter Lynch + Cathie Wood”", "Aggressive growth investor; argues the BUY case from growth, TAM and catalysts.", "growth metrics · analyst consensus · positive catalysts", "0.7"],
    ["FaArrowTrendDown", HEX.bear, "Bear", "“Michael Burry + Jim Chanos”", "Sceptic; argues SELL or WAIT from debt, valuation and cash flow; attacks Bull's logic.", "balance-sheet risks · valuation vs. sector · red flags", "0.5"],
    ["FaChartLine", HEX.tech, "Technical", "“The trend is your friend”", "Reads trend and momentum; must give support, resistance and stop-loss levels.", "90-day prices · RSI · MACD · moving averages", "0.3"],
    ["FaEarthAmericas", HEX.macro, "Macro", "“Ray Dalio style”", "Places the stock in the economic regime: rates, inflation, sector rotation.", "FRED indicators · sector context · news", "0.4"],
  ];
  for (let i = 0; i < 4; i++) {
    const x = 0.6 + i * 3.08, a = agents[i];
    card(s, x, 1.55, 2.85, 5.1, HEX.soft, null, "agent-" + a[2]);
    await circleIcon(s, a[0], x + 0.3, 1.85, 0.8, a[1]);
    txt(s, "temp.", { x: x + 1.55, y: 1.88, w: 1.0, h: 0.25, fontSize: 11, color: HEX.muted, align: "right" });
    txt(s, a[6], { x: x + 1.35, y: 2.1, w: 1.2, h: 0.55, fontSize: 26, bold: true, color: a[1], align: "right" });
    txt(s, a[2], { x: x + 0.3, y: 2.85, w: 2.3, h: 0.45, fontFace: "Cambria", fontSize: 22, bold: true });
    txt(s, a[3], { x: x + 0.3, y: 3.3, w: 2.3, h: 0.35, fontSize: 14, italic: true, color: a[1] });
    txt(s, a[4], { x: x + 0.3, y: 3.75, w: 2.3, h: 1.45, fontSize: 14, valign: "top" });
    txt(s, "TOOLS", { x: x + 0.3, y: 5.3, w: 2.3, h: 0.25, fontSize: 10, bold: true, color: HEX.muted });
    txt(s, a[5], { x: x + 0.3, y: 5.55, w: 2.3, h: 0.95, fontSize: 12, color: HEX.muted, valign: "top" });
  }
  notes(s, "This is the key idea for prompt engineering. All four agents use the same Gemini model. What makes them different: a persona in the system prompt, a separate set of data tools, and a temperature that fits the role. The Bull gets 0.7 for persuasive language; the Technical agent gets 0.3 because it must reproduce exact price levels. Each agent only sees its own tools, so the perspectives stay separate.");

  // ===== 7. Prompt anatomy =====
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Agents and prompts" });
  s.addText("Anatomy of an agent prompt", { placeholder: "title" });
  card(s, 0.6, 1.55, 4.6, 5.1, HEX.accentSoft, HEX.accent, "system");
  txt(s, "SYSTEM MESSAGE", { x: 0.9, y: 1.75, w: 4, h: 0.35, fontSize: 15, bold: true, color: HEX.accent });
  txt(s, "fixed per agent · prompts.py", { x: 0.9, y: 2.1, w: 4, h: 0.3, fontSize: 12, italic: true, color: HEX.muted });
  const sys = [["Persona", "character, role model, tone"], ["Task list", "what to argue, when to concede"],
    ["Output contract", "speech + ---METADATA--- + JSON"], ["Constraints", "snapshot data only; flag stale data"]];
  for (let i = 0; i < 4; i++) {
    const y = 2.6 + i * 0.98;
    s.addShape(pres.shapes.OVAL, { x: 0.9, y, w: 0.45, h: 0.45, fill: { color: HEX.accent }, line: { type: "none" } });
    txt(s, String(i + 1), { x: 0.9, y, w: 0.45, h: 0.45, fontSize: 14, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
    txt(s, sys[i][0], { x: 1.5, y: y - 0.04, w: 3.5, h: 0.35, fontSize: 16, bold: true });
    txt(s, sys[i][1], { x: 1.5, y: y + 0.32, w: 3.5, h: 0.35, fontSize: 13, color: HEX.muted });
  }
  txt(s, "+", { x: 5.25, y: 3.7, w: 0.5, h: 0.6, fontSize: 32, bold: true, color: HEX.muted, align: "center" });
  card(s, 5.8, 1.55, 6.9, 5.1, "FFFFFF", HEX.rule, "user");
  txt(s, "USER MESSAGE", { x: 6.1, y: 1.75, w: 4, h: 0.35, fontSize: 15, bold: true });
  txt(s, "built at run time from the debate state · agents.py", { x: 6.1, y: 2.1, w: 6.3, h: 0.3, fontSize: 12, italic: true, color: HEX.muted });
  const parts = [["Ticker, question, round number", "FFFFFF"], ["Real-time data from this agent's tools (JSON)", HEX.blueSoft],
    ["Data quality: source, as_of, fallback, missing fields", HEX.blueSoft], ["Warnings: last close, fallback or missing data", HEX.warnSoft],
    ["Round 2 only: opposing agents' theses", "FFFFFF"], ["User objections aimed at this agent", HEX.warnSoft],
    ["Rule: invent no companies, people or events", HEX.redSoft]];
  for (let i = 0; i < parts.length; i++) {
    const y = 2.55 + i * 0.56;
    card(s, 6.1, y, 6.3, 0.46, parts[i][1], HEX.rule, "part-" + i);
    txt(s, parts[i][0], { x: 6.3, y, w: 6.0, h: 0.46, fontSize: 14, valign: "middle" });
  }
  notes(s, "Every call has two messages. The system message is fixed per agent and defines who the agent is and how it must answer. The user message is assembled at run time: the ticker and round, the agent's own tool data as JSON, a data-quality block, explicit warnings if a price is only the last close, the other agents' theses in round 2, any user objections, and finally an anti-hallucination rule. We added that last rule after we saw agents inventing unrelated companies.");

  // ===== 8. Bull prompt excerpt =====
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Agents and prompts" });
  s.addText("Example: the Bull agent's system prompt", { placeholder: "title" });
  card(s, 0.6, 1.55, 7.4, 5.1, "F3F5F7", HEX.rule, "code");
  txt(s, "prompts.py · translated from Turkish", { x: 0.85, y: 1.65, w: 6, h: 0.3, fontSize: 11, italic: true, color: HEX.muted });
  const code = [
    ["You are the \"Bull\" agent, an aggressive growth-investor AI.", "1"],
    ["CHARACTER: Peter Lynch + Cathie Wood; data-driven.", "1"],
    ["TASK:", ""],
    ["  1. Produce the BUY theses for the given stock.", ""],
    ["  2. Speak ONLY with data from your tools.", "2"],
    ["  3. Support every argument with concrete numbers.", "2"],
    ["  5. If the data is really bad, say \"not for my portfolio\".", ""],
    ["OUTPUT: speech (max 200 words), then exactly", "3"],
    ["  ---METADATA---", "3"],
    ["  { \"stance\": \"bullish\", \"main_thesis\": ..., \"claims\": [", "3"],
    ["    { metric, value, source, as_of, uncertainty } ], ... }", "3"],
    ["CONSTRAINTS: never present fallback or stale data", "2"],
    ["  as current evidence.", "2"],
  ];
  const mark = { "1": HEX.bull, "2": HEX.tech, "3": HEX.macro };
  txt(s, code.map((c, i) => ({ text: c[0], options: { color: c[1] ? mark[c[1]] : HEX.ink, bold: !!c[1], breakLine: i < code.length - 1 } })),
    { x: 0.85, y: 2.05, w: 7.0, h: 4.45, fontFace: "Courier New", fontSize: 13, valign: "top", paraSpaceAfter: 2 });
  const why = [
    [HEX.bull, "Persona", "A named role model gives the agent a consistent voice and a clear bias to argue from."],
    [HEX.tech, "Grounding", "\"Only tool data\" and numeric evidence keep the debate factual and checkable."],
    [HEX.macro, "Output contract", "Readable speech for the user, structured claims with source and date for the moderator."],
  ];
  for (let i = 0; i < 3; i++) {
    const y = 1.55 + i * 1.75;
    card(s, 8.35, y, 4.35, 1.55, HEX.soft, null, "why-" + i);
    s.addShape(pres.shapes.OVAL, { x: 8.6, y: y + 0.25, w: 0.32, h: 0.32, fill: { color: why[i][0] }, line: { type: "none" } });
    txt(s, why[i][1], { x: 9.05, y: y + 0.2, w: 3.5, h: 0.4, fontSize: 17, bold: true });
    txt(s, why[i][2], { x: 8.6, y: y + 0.65, w: 3.9, h: 0.85, fontSize: 13.5, color: HEX.muted, valign: "top" });
  }
  notes(s, "Here is the real Bull prompt, translated. Green lines set the persona, blue lines ground the agent in data, and amber lines define the output contract. The Bear, Technical and Macro prompts follow the same structure with a different persona and task list; the Technical agent must also return key price levels, the Macro agent the economic regime.");

  // ===== 9. Output contract =====
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Agents and prompts" });
  s.addText("Hybrid output: readable speech plus machine-checkable JSON", { placeholder: "title" });
  card(s, 0.6, 1.55, 6.3, 5.1, "FFFFFF", HEX.rule, "sample");
  txt(s, "Agent response (NVDA, Technical agent, abridged)", { x: 0.85, y: 1.7, w: 5.9, h: 0.3, fontSize: 12, italic: true, color: HEX.muted });
  txt(s, "“The price, 127.53 USD, is below its 20-day average of 145.56. RSI is 32.6 and MACD is under its signal line. The critical level is 145.56.”",
    { x: 0.85, y: 2.1, w: 5.85, h: 1.3, fontSize: 15, italic: true, valign: "top" });
  txt(s, "---METADATA---", { x: 0.85, y: 3.5, w: 5.8, h: 0.35, fontFace: "Courier New", fontSize: 14, bold: true, color: HEX.macro });
  txt(s, [
    { text: "{ \"stance\": \"bearish\",", options: { breakLine: true } },
    { text: "  \"time_horizon\": \"short\",", options: { breakLine: true } },
    { text: "  \"claims\": [{ \"metric\": \"RSI_14\",", options: { breakLine: true } },
    { text: "     \"value\": \"32.64\",", options: { breakLine: true } },
    { text: "     \"source\": \"yfinance-history\" }],", options: { breakLine: true } },
    { text: "  \"key_levels\": { \"support\": \"120.89\",", options: { breakLine: true } },
    { text: "     \"resistance\": \"145.56\" } }" },
  ], { x: 0.85, y: 3.9, w: 5.9, h: 2.5, fontFace: "Courier New", fontSize: 13, valign: "top", color: HEX.ink });
  const flow9 = [["FaCommentDots", HEX.accent, "Speech streams live", "Tokens reach the browser over WebSocket as they are generated."],
    ["FaCode", HEX.tech, "JSON is parsed", "Stance, claims and evidence go into the shared graph state."],
    ["FaShieldHalved", HEX.macro, "Tolerant parser", "Strips code fences, fixes trailing commas, recovers stance and thesis by regex."],
    ["FaTriangleExclamation", HEX.bear, "Isolated failure", "If one agent fails, it is marked failed and the debate continues."]];
  for (let i = 0; i < 4; i++) {
    const y = 1.6 + i * 1.27;
    await circleIcon(s, flow9[i][0], 7.3, y, 0.7, flow9[i][1]);
    txt(s, flow9[i][2], { x: 8.2, y: y - 0.02, w: 4.5, h: 0.38, fontSize: 17, bold: true });
    txt(s, flow9[i][3], { x: 8.2, y: y + 0.36, w: 4.5, h: 0.75, fontSize: 13.5, color: HEX.muted, valign: "top" });
  }
  notes(s, "Each agent answers in two parts. The speech before the separator streams to the screen in real time. The JSON after it is what the program uses: every claim has a metric, a value, a source and a date. LLMs do not always produce valid JSON, so our parser is defensive. This was one of the real bugs we fixed: Gemini sometimes returned truncated JSON or a list of content parts.");

  // ===== 10. Moderator / round 2 / synthesis =====
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Agents and prompts" });
  s.addText("Moderator, round 2 and synthesis prompts", { placeholder: "title" });
  const cols = [
    ["FaGavel", HEX.accent, "Moderator", "temperature 0.2 · raw JSON only",
      ["Compares all four first-round outputs", "NOT a contradiction: different time horizons, different expertise, or just Bull vs. Bear direction", "Real one: same topic, conflicting evidence", "Flags each with requires_debate"]],
    ["FaComments", HEX.tech, "Round 2", "only the agents involved",
      ["Each sees only its own contradictions", "Gets the opposing claim and evidence", "Told to change its position if needed", "Returns revised position and position_changed"]],
    ["FaFileLines", HEX.bull, "Synthesis", "temperature 0.3 · raw JSON only",
      ["Verdict: BUY, HOLD, SELL or WAIT", "Must not force consensus or invent a round 2", "Must answer every user objection", "Rule-based fallback if the call fails"]],
  ];
  for (let i = 0; i < 3; i++) {
    const x = 0.6 + i * 4.1, c3 = cols[i];
    card(s, x, 1.55, 3.85, 5.1, HEX.soft, null, "col-" + c3[2]);
    await circleIcon(s, c3[0], x + 0.3, 1.8, 0.75, c3[1]);
    txt(s, c3[2], { x: x + 1.2, y: 1.8, w: 2.5, h: 0.42, fontFace: "Cambria", fontSize: 21, bold: true });
    txt(s, c3[3], { x: x + 1.2, y: 2.22, w: 2.6, h: 0.32, fontSize: 12, italic: true, color: HEX.muted });
    txt(s, c3[4].map((t, j) => ({ text: t, options: { bullet: true, breakLine: j < c3[4].length - 1 } })),
      { x: x + 0.3, y: 2.85, w: 3.35, h: 3.6, fontSize: 14, valign: "top", paraSpaceAfter: 8 });
  }
  notes(s, "The moderator prompt is mostly about what is NOT a contradiction. Without these rules the moderator flagged every Bull-versus-Bear disagreement and the debate never ended. Round 2 is targeted: only the agents named in a contradiction speak, and they may change their mind. The synthesis prompt forbids forced consensus and hiding unresolved points. In our test runs the moderator usually found no real contradiction, so round 2 was skipped and model calls were saved.");

  // ===== 11. Grounding & reliability =====
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Agents and prompts" });
  s.addText("Grounding keeps agents factual; failover keeps the demo alive", { placeholder: "title" });
  const half = async (x, title, ic, col, items) => {
    card(s, x, 1.55, 5.9, 5.1, HEX.soft, null, title);
    await circleIcon(s, ic, x + 0.3, 1.8, 0.75, col);
    txt(s, title, { x: x + 1.2, y: 1.9, w: 4.5, h: 0.5, fontFace: "Cambria", fontSize: 21, bold: true });
    for (let i = 0; i < items.length; i++) {
      const y = 2.85 + i * 0.92;
      txt(s, items[i][0], { x: x + 0.3, y, w: 5.3, h: 0.35, fontSize: 15, bold: true });
      txt(s, items[i][1], { x: x + 0.3, y: y + 0.34, w: 5.3, h: 0.5, fontSize: 13, color: HEX.muted, valign: "top" });
    }
  };
  await half(0.6, "Grounding", "FaDatabase", HEX.accent, [
    ["One shared snapshot", "Finnhub, Yahoo, SEC EDGAR, FRED and NewsAPI, fetched once per analysis."],
    ["Data-quality metadata", "Source, date and fallback flag for every field, passed into the prompt."],
    ["Units normalised", "Finnhub percentages fixed; missing values sent as null, never as 0."],
    ["Anti-hallucination rule", "No companies, people or events that are not in the data."]]);
  await half(6.8, "Reliability", "FaBolt", HEX.macro, [
    ["API key pool", "Keys rotate; an invalid key leaves the pool at its first failure."],
    ["Model fallback", "Ordered list of free Gemini models; paid models are filtered out."],
    ["Error classification", "Quota, server, auth and bad-request errors are handled differently."],
    ["Graceful degradation", "Failed agent → marked; failed synthesis → rule-based report."]]);
  notes(s, "Grounding is what makes the agents trustworthy: every agent receives the same verified snapshot with metadata about freshness. During testing we found that Finnhub reports percentages as whole numbers, so agents were quoting values one hundred times too large; we fixed the units. Reliability matters for a live demo on free-tier quotas: two of our five API keys were invalid, and the system simply removed them and continued.");

  // ===== 12. Confidence =====
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Agents and prompts" });
  s.addText("Confidence is computed, not asked of the model", { placeholder: "title" });
  s.addChart(pres.charts.DOUGHNUT, [{ name: "Weight", labels: ["Evidence strength", "Data quality", "Agreement", "Contradiction resolution"], values: [45, 30, 15, 10] }], {
    x: 0.5, y: 1.55, w: 4.6, h: 4.0, holeSize: 55, chartColors: [HEX.accent, HEX.tech, HEX.macro, HEX.bear],
    showLegend: false, showPercent: true, showValue: false, dataLabelColor: "FFFFFF", dataLabelFontSize: 13, dataLabelFontBold: true,
    dataLabelFontFace: "+mn-lt", showTitle: false,
  });
  const leg = [[HEX.accent, "Evidence strength", "claims and evidence per agent"], [HEX.tech, "Data quality", "missing, stale or fallback data lowers it"],
    [HEX.macro, "Agreement", "majority stance, capped at 0.75"], [HEX.bear, "Contradiction resolution", "debated conflicts that changed a position"]];
  for (let i = 0; i < 4; i++) {
    const y = 1.75 + i * 0.85;
    s.addShape(pres.shapes.RECTANGLE, { x: 5.2, y: y + 0.07, w: 0.25, h: 0.25, fill: { color: leg[i][0] }, line: { type: "none" } });
    txt(s, leg[i][1], { x: 5.6, y, w: 2.6, h: 0.35, fontSize: 15, bold: true });
    txt(s, leg[i][2], { x: 5.6, y: y + 0.33, w: 2.6, h: 0.45, fontSize: 12, color: HEX.muted, valign: "top" });
  }
  txt(s, "Unanimous agents with poor data cannot score high. The score is an evidence index, not a probability.",
    { x: 0.6, y: 5.75, w: 7.6, h: 0.7, fontSize: 14, italic: true, color: HEX.muted });
  shot(s, "report.png", 8.45, 1.75, 4.25);
  txt(s, "NVDA report: verdict WAIT, confidence 92.5", { x: 8.45, y: 4.5, w: 4.25, h: 0.3, fontSize: 12, italic: true, color: HEX.muted, align: "center" });
  notes(s, "LLMs are badly calibrated when you ask them how confident they are, so we compute the score with a transparent formula. Forty-five percent comes from evidence, thirty from data quality, fifteen from agreement and ten from resolving contradictions. Agreement is capped, so four agents agreeing on bad data still cannot reach a high score. The interface also says clearly that this is not a probability.");

  // ===== 13. Demo =====
  pres.addSection({ title: "Demo and results" });
  s = pres.addSlide({ masterName: "DARK", sectionTitle: "Demo and results" });
  s.addText("Live demo", { placeholder: "title" });
  const demo = [["Start an analysis", "enter NVDA and watch the data snapshot load"], ["Watch the debate", "four agents stream their arguments in parallel"],
    ["Object to an agent", "challenge the Bear while it is still writing"], ["Read the report", "verdict, confidence, risks and the answer to our objection"],
    ["Portfolio and Telegram", "track holdings; send the report to the phone"]];
  for (let i = 0; i < demo.length; i++) {
    const y = 2.0 + i * 0.92;
    s.addShape(pres.shapes.OVAL, { x: 0.8, y, w: 0.55, h: 0.55, fill: { color: HEX.accent }, line: { color: HEX.mint, width: 1 } });
    txt(s, String(i + 1), { x: 0.8, y, w: 0.55, h: 0.55, fontSize: 17, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
    txt(s, demo[i][0], { x: 1.6, y: y - 0.04, w: 4.8, h: 0.38, fontSize: 18, bold: true, color: "FFFFFF" });
    txt(s, demo[i][1], { x: 1.6, y: y + 0.33, w: 4.8, h: 0.35, fontSize: 14, color: "C9DAD4" });
  }
  shot(s, "live_debate.png", 6.85, 2.0, 5.85);
  txt(s, "Round 1 in progress: the Bear agent's argument streams live", { x: 6.85, y: 5.75, w: 5.85, h: 0.3, fontSize: 12, italic: true, color: "C9DAD4", align: "center" });
  notes(s, "Switch to the browser now. Demo plan, about seven minutes: 1) enter NVDA; 2) point out the progress bar and the four agents streaming in parallel; 3) while the Bear is writing, press 'Itiraz' (Object) and send a short objection; 4) when the report appears, show the verdict, the confidence breakdown and the 'User objections' section that answers us; 5) open the portfolio, and if time allows send the report to Telegram. Backup: if the network fails, use the screenshots in the report.");

  // ===== 14. Results =====
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Demo and results" });
  s.addText("Results and what we learned", { placeholder: "title" });
  const stats = [["~30 s", "full NVDA debate: round 1 in parallel ≈ 12 s, moderator ≈ 6 s, synthesis ≈ 11 s"],
    ["101", "automated tests in 17 files, no network or LLM needed"], ["9", "real defects found and fixed before the demo, from JSON parsing to data units"]];
  for (let i = 0; i < 3; i++) {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.55, 3.85, 2.2, HEX.accentSoft, null, "stat-" + i);
    txt(s, stats[i][0], { x: x + 0.3, y: 1.7, w: 3.3, h: 0.95, fontFace: "Cambria", fontSize: 48, bold: true, color: HEX.accent });
    txt(s, stats[i][1], { x: x + 0.3, y: 2.7, w: 3.3, h: 0.95, fontSize: 13.5, color: HEX.ink, valign: "top" });
  }
  txt(s, "Lessons", { x: 0.6, y: 4.1, w: 6, h: 0.4, fontFace: "Cambria", fontSize: 20, bold: true });
  txt(s, [
    { text: "Personas and separate tools produce genuinely different arguments from one model and one dataset.", options: { bullet: true, breakLine: true } },
    { text: "Telling the moderator what is NOT a contradiction mattered more than telling it what is.", options: { bullet: true, breakLine: true } },
    { text: "Most failures were engineering, not modelling: output formats, data units and API errors.", options: { bullet: true } },
  ], { x: 0.6, y: 4.55, w: 6.6, h: 2.1, fontSize: 15, valign: "top", paraSpaceAfter: 8 });
  txt(s, "Next steps", { x: 7.6, y: 4.1, w: 5, h: 0.4, fontFace: "Cambria", fontSize: 20, bold: true });
  txt(s, [
    { text: "Back-test verdicts to calibrate the confidence score", options: { bullet: true, breakLine: true } },
    { text: "Retrieval over earnings calls and annual reports", options: { bullet: true, breakLine: true } },
    { text: "More agents chosen by the moderator (ESG, sector)", options: { bullet: true } },
  ], { x: 7.6, y: 4.55, w: 5.1, h: 2.1, fontSize: 15, valign: "top", paraSpaceAfter: 8 });
  notes(s, "A full debate takes about half a minute. We have 101 automated tests. Before the demo we did a structured review and fixed nine real defects. Our main lesson: the model is only one part; prompts, orchestration and plain engineering decide whether the output is reliable.");

  // ===== 15. Thanks =====
  s = pres.addSlide({ masterName: "DARK", sectionTitle: "Demo and results" });
  s.addText("Thank you — questions?", { placeholder: "title" });
  txt(s, "BorsaMeclisi turns one model into a balanced, auditable research debate.", { x: 0.8, y: 1.9, w: 7.2, h: 1.0, fontFace: "Cambria", fontSize: 22, color: "DCE8E4" });
  txt(s, [
    { text: "Berkay Çevirici", options: { breakLine: true } },
    { text: "Orhan Çardak", options: { breakLine: true } },
    { text: "Berkay Avcıoğlu", options: { breakLine: true } },
    { text: "Batuhan Hasanoğlu" },
  ], { x: 0.8, y: 3.4, w: 5, h: 1.7, fontSize: 18, color: "FFFFFF", paraSpaceAfter: 4 });
  txt(s, "SENG 481 – Introduction to Generative AI · December 2026", { x: 0.8, y: 6.3, w: 8, h: 0.35, fontSize: 13, color: HEX.mint });
  txt(s, "Educational project. Outputs are not investment advice.", { x: 0.8, y: 5.6, w: 8, h: 0.35, fontSize: 13, italic: true, color: "9DB3AC" });
  for (let i = 0; i < 4; i++) {
    await circleIcon(s, ring[i][0], 8.9 + i * 0.95, 3.4, 0.75, ring[i][1]);
  }
  notes(s, "Thank you. We are happy to answer questions about the prompts, the debate flow or the implementation.");

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})().catch(e => { console.error(e); process.exit(1); });
