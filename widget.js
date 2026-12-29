// Расписание звонков ГАПОУ СО «ЕМК» — 1 курс
const SCHEDULE = "[https://raw.githubusercontent.com/sqwezzzzy/emk-schedule/refs/heads/main/schedule.json?token=GHSAT0AAAAAAEV6B5HCL4ZBG2DZCTBWWJ3I2ZTPMCA]"; [
  { label: "СЕЙЧАС ПАРА", slot: "I пара",      title: "I пара",      start: "08:00", end: "09:30" },
  { label: "ПЕРЕРЫВ",     slot: null,          title: "Перемена",    start: "09:30", end: "09:40" },
  { label: "СЕЙЧАС ПАРА", slot: "II пара (1)", title: "II пара (1)", start: "09:40", end: "10:25" },
  { label: "ОБЕД",        slot: null,          title: "Обед",        start: "10:25", end: "11:05" },
  { label: "СЕЙЧАС ПАРА", slot: "II пара (2)", title: "II пара (2)", start: "11:05", end: "11:50" },
  { label: "ПЕРЕРЫВ",     slot: null,          title: "Перемена",    start: "11:50", end: "12:00" },
  { label: "СЕЙЧАС ПАРА", slot: "III пара",    title: "III пара",    start: "12:00", end: "13:30" },
  { label: "ПЕРЕРЫВ",     slot: null,          title: "Перемена",    start: "13:30", end: "13:40" },
  { label: "СЕЙЧАС ПАРА", slot: "IV пара",     title: "IV пара",     start: "13:40", end: "15:10" }
];

// Вставь сюда свою raw-ссылку на schedule.json из репозитория emk-schedule
const SCHEDULE_URL = "";

// Правила подстановки кабинета по названию пары (если в JSON кабинет не указан)
const ROOM_FALLBACKS = [
  { match: /физик/i,     room: "каб. 204" },
  { match: /математ/i,    room: "каб. 301" },
  { match: /истори/i,     room: "каб. 112" },
  { match: /информат/i,   room: "каб. 405" }
];

let remoteLessons = [];

function toMinutes(hhmm) {
  const [h, m] = hhmm.split(":").map(Number);
  return h * 60 + m;
}

function formatTime(hhmm) {
  return hhmm.startsWith("0") ? hhmm.slice(1) : hhmm;
}

function formatRemaining(mins) {
  if (mins <= 0) return "Меньше мин";
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  if (h > 0 && m > 0) return `${h} ч ${m} мин до конца`;
  if (h > 0) return `${h} ч до конца`;
  return `${m} мин до конца`;
}

function resolveRoom(subject, roomFromJson) {
  if (roomFromJson && roomFromJson.trim()) return roomFromJson.trim();
  const rule = ROOM_FALLBACKS.find((item) => item.match.test(subject || ""));
  return rule ? rule.room : "";
}

function findLessonForSlot(slotName, index) {
  if (!slotName || !Array.isArray(remoteLessons) || remoteLessons.length === 0) {
    return null;
  }
  const byTime = remoteLessons.find((l) =>
    (l.time || "").toLowerCase().includes(slotName.toLowerCase())
  );
  return byTime || remoteLessons[index] || null;
}

function formatLessonLine(lesson, fallbackTitle) {
  if (!lesson) return { title: fallbackTitle, meta: "" };
  const subject = (lesson.subject || fallbackTitle).trim();
  const teacher = (lesson.teacher || "").trim();
  const room = resolveRoom(subject, lesson.room);
  const metaParts = [teacher, room].filter(Boolean);
  return {
    title: subject,
    meta: metaParts.join(" · ")
  };
}

async function fetchSchedule() {
  if (!SCHEDULE_URL) return;
  try {
    const res = await fetch(`${SCHEDULE_URL}?t=${Date.now()}`, { cache: "no-store" });
    if (!res.ok) return;
    const data = await res.json();
    if (Array.isArray(data.lessons)) {
      remoteLessons = data.lessons;
    }
  } catch (_) {
    // Оставляем последнее загруженное состояние или расписание звонков
  }
}

function updateWidget() {
  const now = new Date();
  const currentMins = now.getHours() * 60 + now.getMinutes();

  const statusLabel = document.getElementById("statusLabel");
  const currentTitle = document.getElementById("currentTitle");
  const currentMeta = document.getElementById("currentMeta");
  const currentTime = document.getElementById("currentTime");
  const countdown = document.getElementById("countdown");
  const nextTitle = document.getElementById("nextTitle");
  const nextMeta = document.getElementById("nextMeta");
  const nextTime = document.getElementById("nextTime");

  let activeIndex = -1;
  for (let i = 0; i < SCHEDULE.length; i++) {
    const start = toMinutes(SCHEDULE[i].start);
    const end = toMinutes(SCHEDULE[i].end);
    if (currentMins >= start && currentMins < end) {
      activeIndex = i;
      break;
    }
  }

  if (activeIndex !== -1) {
    const item = SCHEDULE[activeIndex];
    const next = SCHEDULE[activeIndex + 1];
    const left = toMinutes(item.end) - currentMins;

    statusLabel.textContent = item.label;
    currentTime.textContent = `${formatTime(item.start)} – ${formatTime(item.end)}`;
    countdown.textContent = formatRemaining(left);

    if (item.slot) {
      const lesson = findLessonForSlot(item.slot, activeIndex);
      const formatted = formatLessonLine(lesson, item.title);
      currentTitle.textContent = formatted.title;
      if (currentMeta) currentMeta.textContent = formatted.meta;
    } else {
      currentTitle.textContent = item.title;
      if (currentMeta) currentMeta.textContent = "";
    }

    if (next) {
      if (next.slot) {
        const nextLesson = findLessonForSlot(next.slot, activeIndex + 1);
        const formattedNext = formatLessonLine(nextLesson, next.title);
        nextTitle.textContent = formattedNext.title;
        if (nextMeta) nextMeta.textContent = formattedNext.meta;
      } else {
        nextTitle.textContent = next.title;
        if (nextMeta) nextMeta.textContent = "";
      }
      nextTime.textContent = `${formatTime(next.start)} – ${formatTime(next.end)}`;
    } else {
      nextTitle.textContent = "Это последняя пара";
      if (nextMeta) nextMeta.textContent = "";
      nextTime.textContent = "";
    }
  } else if (currentMins < toMinutes(SCHEDULE[0].start)) {
    const first = SCHEDULE[0];
    const left = toMinutes(first.start) - currentMins;
    const firstLesson = findLessonForSlot(first.slot, 0);
    const formattedFirst = formatLessonLine(firstLesson, first.title);

    statusLabel.textContent = "СКОРО";
    currentTitle.textContent = "До пар";
    if (currentMeta) currentMeta.textContent = "";
    currentTime.textContent = `с ${formatTime(first.start)}`;
    countdown.textContent = `Через ${left >= 60 ? Math.floor(left / 60) + " ч " : ""}${left % 60} мин`;
    nextTitle.textContent = formattedFirst.title;
    if (nextMeta) nextMeta.textContent = formattedFirst.meta;
    nextTime.textContent = `${formatTime(first.start)} – ${formatTime(first.end)}`;
  } else {
    statusLabel.textContent = "СЕЙЧАС";
    currentTitle.textContent = "Пары закончились";
    if (currentMeta) currentMeta.textContent = "";
    currentTime.textContent = "После 15:10";
    countdown.textContent = "Отдых";
    nextTitle.textContent = "Завтра I пара";
    if (nextMeta) nextMeta.textContent = "";
    nextTime.textContent = "8:00 – 9:30";
  }
}

async function refreshAll() {
  await fetchSchedule();
  updateWidget();
}

document.getElementById("refreshBtn").addEventListener("click", refreshAll);
refreshAll();
setInterval(refreshAll, 60000);
