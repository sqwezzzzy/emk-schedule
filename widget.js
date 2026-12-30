const TZ = "Asia/Yekaterinburg";

function getYekaterinburgParts(date = new Date()) {
  const fmt = new Intl.DateTimeFormat("en-CA", {
    timeZone: TZ,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
  const parts = Object.fromEntries(
    fmt.formatToParts(date).map((p) => [p.type, p.value])
  );
  const ymd = `${parts.year}-${parts.month}-${parts.day}`;
  const nowMin = Number(parts.hour) * 60 + Number(parts.minute);
  return { ymd, nowMin };
}

function toMin(hhmm) {
  const [h, m] = hhmm.split(":").map(Number);
  return h * 60 + m;
}

/**
 * schedule = {
 *   date: "2026-12-30", // YYYY-MM-DD в Asia/Yekaterinburg
 *   lessons: [
 *     { title: "Литература", room: "202", start: "10:15", end: "11:50" }
 *   ]
 * }
 */
function buildScheduleWidgetState(schedule, now = new Date()) {
  const { ymd: todayYek, nowMin } = getYekaterinburgParts(now);

  if (!schedule || schedule.date !== todayYek) {
    return {
      mode: "NO_CLASSES",
      headerMeta: `${todayYek} · КЭШ УСТАРЕЛ`,
      currentTitle: "ПАР НЕТУ",
      currentSub: schedule?.date
        ? `Данные за ${schedule.date} · отдых`
        : "Нет расписания на сегодня",
      nextHeader: "ДАЛЬШЕ",
      nextItems: ["ПАР НЕТУ", "Свободный день"],
    };
  }

  const lessons = Array.isArray(schedule.lessons) ? schedule.lessons : [];
  if (lessons.length === 0) {
    return {
      mode: "NO_CLASSES",
      headerMeta: `${todayYek} · ВЫХОДНОЙ`,
      currentTitle: "ПАР НЕТУ",
      currentSub: "Сегодня занятий нет · отдых",
      nextHeader: "ДАЛЬШЕ",
      nextItems: ["ПАР НЕТУ"],
    };
  }

  const active = lessons.find(
    (l) => nowMin >= toMin(l.start) && nowMin < toMin(l.end)
  );
  const upcoming = lessons.filter((l) => toMin(l.start) > nowMin);
  const remainingFromNow = lessons.filter((l) => toMin(l.end) > nowMin);

  if (remainingFromNow.length === 0) {
    return {
      mode: "FINISHED",
      headerMeta: `${todayYek} · ЗАВЕРШЕНО`,
      currentTitle: "ПАР НЕТУ",
      currentSub: "Все пары закончились · отдых",
      nextHeader: "ДАЛЬШЕ",
      nextItems: ["ПАР НЕТУ"],
    };
  }

  return {
    mode: active ? "IN_CLASS" : "BREAK",
    headerMeta: `${todayYek} · ЕКБ`,
    currentTitle: active ? active.title : upcoming[0].title,
    currentSub: active
      ? `каб. ${active.room} · ${active.start}–${active.end}`
      : `Следующая в ${upcoming[0].start} · каб. ${upcoming[0].room}`,
    nextHeader: "ДАЛЬШЕ",
    nextItems: remainingFromNow.map(
      (l) => `${l.start}–${l.end}  ${l.title} (${l.room})`
    ),
  };
}
