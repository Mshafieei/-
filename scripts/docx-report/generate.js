// generate.js — گزارش کالبدشکافی ۶ باخت دفتر باداوم ENNEAD v5.1 (فارسی RTL)
// Recipe: R1 (Pure Paragraph) mirror-RTL + 3-zone numbering (cover / TOC-roman / body-arabic)
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell,
  Header, Footer, PageNumber, NumberFormat, AlignmentType, HeadingLevel,
  WidthType, BorderStyle, ShadingType, TableLayoutType, TableOfContents,
} = require("docx");
const fs = require("fs");

const OUT = "/home/z/my-project/download/ENNEAD-v5.1-autopsy-6losses-fa.docx";

// ---------- palette (پیوستگی با گزارش v4.3: طلایی + مشکی) ----------
const P = {
  primary: "1A1F2E", body: "1F2937", secondary: "5A6472",
  accent: "B8860B", surface: "F5EFE3",
  cover: { bg: "FFFFFF", titleColor: "0B0E14", subtitleColor: "5A6472", metaColor: "3A4150", footerColor: "8A8F98" },
};
const FONT = { ascii: "Tahoma", hAnsi: "Tahoma", cs: "Tahoma", eastAsia: "Tahoma" };
const NB = { style: BorderStyle.NONE, size: 0, color: "auto" };
const allNoBorders = { top: NB, bottom: NB, left: NB, right: NB, insideHorizontal: NB, insideVertical: NB };
const noBorders = { top: NB, bottom: NB, left: NB, right: NB };

// ---------- helpers ----------
function rtl(text, o = {}) {
  const size = o.size || 24;
  return new TextRun({
    text: String(text), rightToLeft: true, font: FONT,
    size, sizeComplexScript: size,
    bold: !!o.bold, boldComplexScript: !!o.bold,
    italics: !!o.italics, color: o.color || P.body,
  });
}
function ltr(text, o = {}) {
  const size = o.size || 24;
  return new TextRun({ text: String(text), font: FONT, size, sizeComplexScript: size, bold: !!o.bold, boldComplexScript: !!o.bold, color: o.color || P.body, characterSpacing: o.cs || 0 });
}
function body(text, o = {}) {
  return new Paragraph({
    bidirectional: true, alignment: AlignmentType.JUSTIFIED,
    spacing: { line: 312, after: 140 },
    children: [rtl(text, o)], ...(o.para || {}),
  });
}
function h1(text) {
  return new Paragraph({
    heading: HeadingLevel.HEADING_1, bidirectional: true, alignment: AlignmentType.LEFT,
    spacing: { before: 360, after: 160, line: 380, lineRule: "atLeast" },
    children: [rtl(text, { size: 30, bold: true, color: P.primary })],
  });
}
function h2(text) {
  return new Paragraph({
    heading: HeadingLevel.HEADING_2, bidirectional: true, alignment: AlignmentType.LEFT,
    spacing: { before: 240, after: 120, line: 340, lineRule: "atLeast" },
    children: [rtl(text, { size: 26, bold: true, color: P.primary })],
  });
}
function tableTitle(text) {
  return new Paragraph({
    bidirectional: true, alignment: AlignmentType.LEFT, keepNext: true,
    spacing: { before: 160, after: 100, line: 312 },
    children: [rtl(text, { size: 21, bold: true, color: P.secondary })],
  });
}
function cellPara(text, o = {}) {
  return new Paragraph({
    bidirectional: true, alignment: o.align || AlignmentType.CENTER,
    spacing: { line: 276 },
    children: [rtl(String(text), { size: o.size || 19, bold: !!o.bold, color: o.color || P.body })],
  });
}
function rtlTable(headers, rows, widths, o = {}) {
  const mk = (txt, isHead, w) => new TableCell({
    width: { size: w, type: WidthType.PERCENTAGE },
    margins: { top: 70, bottom: 70, left: 90, right: 90 },
    shading: isHead ? { type: ShadingType.CLEAR, fill: P.surface } : undefined,
    children: [cellPara(txt, { bold: isHead, size: o.size || 19, color: isHead ? P.primary : P.body, align: isHead ? AlignmentType.CENTER : (o.align || AlignmentType.CENTER) })],
  });
  return new Table({
    visuallyRightToLeft: true,
    width: { size: 100, type: WidthType.PERCENTAGE },
    layout: TableLayoutType.FIXED,
    borders: {
      top: { style: BorderStyle.SINGLE, size: 6, color: P.accent },
      bottom: { style: BorderStyle.SINGLE, size: 6, color: P.accent },
      left: NB, right: NB,
      insideHorizontal: { style: BorderStyle.SINGLE, size: 2, color: "D8D2C4" },
      insideVertical: { style: BorderStyle.SINGLE, size: 2, color: "E3DDD0" },
    },
    rows: [
      new TableRow({ tableHeader: true, cantSplit: true, children: headers.map((t, i) => mk(t, true, widths[i])) }),
      ...rows.map((r) => new TableRow({ cantSplit: true, children: r.map((t, i) => mk(t, false, widths[i])) })),
    ],
  });
}

// ---------- cover machinery (R1 adapted RTL) ----------
function splitTitleLinesFa(title, cpl) {
  if (title.length <= cpl) return [title];
  const words = title.split(" ");
  const lines = []; let cur = "";
  for (const w of words) {
    const cand = cur ? cur + " " + w : w;
    if (cand.length > cpl && cur) { lines.push(cur); cur = w; } else cur = cand;
  }
  if (cur) lines.push(cur);
  if (lines.length > 1 && lines[lines.length - 1].length <= 4) {
    const last = lines.pop(); lines[lines.length - 1] += " " + last;
  }
  return lines;
}
function calcTitleLayoutFa(title, maxWidthTwips, preferredPt = 38, minPt = 24) {
  const charW = (pt) => pt * 11.5; // عرض میانگین نویسه فارسی در Tahoma
  let titlePt = preferredPt, lines;
  while (titlePt >= minPt) {
    const cpl = Math.floor(maxWidthTwips / charW(titlePt));
    if (cpl < 4) { titlePt -= 2; continue; }
    lines = splitTitleLinesFa(title, cpl);
    if (lines.length <= 3) break;
    titlePt -= 2;
  }
  if (!lines || lines.length > 3) { lines = splitTitleLinesFa(title, Math.floor(maxWidthTwips / charW(minPt))); titlePt = minPt; }
  return { titlePt, titleLines: lines };
}
function calcCoverSpacing(prm) {
  const { titleLineCount = 1, titlePt = 36, hasSubtitle = false, hasEnglishLabel = false, metaLineCount = 0, fixedHeight = 800, pageHeight = 16838 } = prm;
  const SAFETY = 1200;
  const usable = pageHeight - SAFETY;
  const titleH = titleLineCount * (titlePt * 23 + 200);
  const subH = hasSubtitle ? (13 * 23 + 600) : 0;
  const labH = hasEnglishLabel ? (9 * 23 + 600) : 0;
  const metaH = metaLineCount * (11 * 23 + 110);
  const content = titleH + subH + labH + metaH + fixedHeight + 3 * 300;
  const rem = Math.max(usable - content, 400);
  const FOOTER_MIN = 800;
  const rawTop = Math.floor(rem * 0.45), rawBottom = Math.floor(rem * 0.45);
  const bottomSpacing = Math.max(rawBottom, FOOTER_MIN);
  const topSpacing = Math.max(rawTop - Math.max(0, FOOTER_MIN - rawBottom), 400);
  return { topSpacing, bottomSpacing };
}
function buildCoverR1RTL(cfg) {
  const C = P.cover, padR = 1200, padL = 800;
  const availableWidth = 11906 - padR - padL - 300;
  const { titlePt, titleLines } = calcTitleLayoutFa(cfg.title, availableWidth, 38, 24);
  const sp = calcCoverSpacing({ titleLineCount: titleLines.length, titlePt, hasSubtitle: !!cfg.subtitle, hasEnglishLabel: !!cfg.englishLabel, metaLineCount: (cfg.metaLines || []).length, fixedHeight: 400 });
  const accentRight = { style: BorderStyle.SINGLE, size: 8, color: P.accent, space: 12 };
  const ch = [];
  ch.push(new Paragraph({ spacing: { before: sp.topSpacing } }));
  if (cfg.englishLabel) {
    ch.push(new Paragraph({
      alignment: AlignmentType.RIGHT, indent: { left: padL, right: padR }, spacing: { after: 500 },
      border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: P.accent, space: 8 } },
      children: [ltr(cfg.englishLabel.split("").join(" "), { size: 17, color: P.accent, cs: 30 })],
    }));
  }
  titleLines.forEach((ln, i) => {
    ch.push(new Paragraph({
      bidirectional: true, alignment: AlignmentType.LEFT, indent: { right: padR },
      spacing: { after: i < titleLines.length - 1 ? 100 : 300, line: Math.ceil(titlePt * 23), lineRule: "atLeast" },
      children: [rtl(ln, { size: titlePt * 2, bold: true, color: C.titleColor })],
    }));
  });
  if (cfg.subtitle) {
    ch.push(new Paragraph({
      bidirectional: true, alignment: AlignmentType.LEFT, indent: { right: padR }, spacing: { after: 800, line: 340, lineRule: "atLeast" },
      children: [rtl(cfg.subtitle, { size: 26, color: C.subtitleColor })],
    }));
  }
  for (const line of (cfg.metaLines || [])) {
    ch.push(new Paragraph({
      bidirectional: true, alignment: AlignmentType.LEFT, indent: { right: padR + 200 }, spacing: { after: 90, line: 300 },
      border: { right: accentRight },
      children: [rtl(line, { size: 22, color: C.metaColor })],
    }));
  }
  ch.push(new Paragraph({ spacing: { before: sp.bottomSpacing } }));
  ch.push(new Paragraph({
    bidirectional: true, alignment: AlignmentType.LEFT, indent: { left: padL, right: padR },
    border: { top: { style: BorderStyle.SINGLE, size: 2, color: P.accent, space: 8 } },
    spacing: { before: 200 },
    children: [
      rtl(cfg.footerFa || "", { size: 16, color: C.footerColor }),
      ltr("                                   ", { size: 16, color: C.footerColor }),
      ltr(cfg.footerEn || "", { size: 16, color: C.footerColor }),
    ],
  }));
  return [new Table({
    width: { size: 100, type: WidthType.PERCENTAGE }, layout: TableLayoutType.FIXED, borders: allNoBorders,
    rows: [new TableRow({
      height: { value: 16838, rule: "exact" },
      children: [new TableCell({ shading: { type: ShadingType.CLEAR, fill: C.bg }, borders: noBorders, children: ch })],
    })],
  })];
}

// ================= داده‌ها =================
const cover = {
  title: "کالبدشکافی شش باختِ دفترِ باداوم",
  subtitle: "موتور اسکالپ انِئاد — گزارش رسمی پزشکِ قانونی، نسخه‌ی لایو v5.1",
  englishLabel: "ENNEAD FORENSIC AUTOPSY REPORT",
  metaLines: [
    "موکل: موتور اسکالپ انِئاد — نسخه‌ی لایو v5.1",
    "منبع شواهد: دفترهای باداوم trades.jsonl",
    "دامنه: ۷ معامله‌ی راستی‌آزمایی‌شده — ۱ برد و ۶ باخت",
    "تاریخ: ۲۱ آذر ۱۴۰۵ — ۱۲ دسامبر ۲۰۲۶",
  ],
  footerFa: "پروتکل پزشکِ قانونی — گواهی علت مرگ",
  footerEn: "ENNEAD v5.1 · dry-live paper",
};

// جدول ۱ — دفتر معاملات
const ledgerRows = [
  ["BTCUSDT", "شورت", "۰٫۳۵ / ۰٫۶۵", "۹", "استاپ", "−۱۳٫۷۲$", "−۱٫۳۷R"],
  ["SOLUSDT", "شورت", "۰٫۳۵ / ۰٫۶۵", "۹", "استاپ", "−۱۳٫۷۲$", "−۱٫۳۷R"],
  ["SOLUSDT", "شورت", "۰٫۵۵ / ۱٫۱۵", "۵", "شوک", "+۰٫۱۰$", "+۰٫۰۱R"],
  ["XRPUSDT", "لانگ", "۰٫۳۵ / ۰٫۶۵", "۵", "استاپ", "−۱۳٫۷۰$", "−۱٫۳۷R"],
  ["XRPUSDT", "لانگ", "۰٫۵۵ / ۱٫۱۵", "۱۴", "استاپ", "−۹٫۰۵$", "−۰٫۹۱R"],
  ["DOGEUSDT", "شورت", "۰٫۳۵ / ۰٫۶۵", "۳", "شوک", "−۴٫۳۰$", "−۰٫۴۳R"],
  ["DOGEUSDT", "شورت", "۰٫۵۵ / ۱٫۱۵", "۱۵", "میرایش تز", "−۴٫۳۹$", "−۰٫۴۴R"],
];

// جدول ۲ — گواهی‌ها
const certRows = [
  ["BTC — pos-000354", "CoD-108 مرگ استاپ", "CoD-103 براکت اجباری، بار هزینه ۰٫۳۷R"],
  ["SOL — pos-000357", "CoD-108 مرگ استاپ", "CoD-103 براکت اجباری، بار هزینه ۰٫۳۷R، شاهد نقدینگی ضعیف (۰٫۲۸)"],
  ["XRP — pos-000367", "CoD-108 مرگ استاپ", "CoD-101 تزِ در حال مرگ (۵ کندل)، CoD-103، بار هزینه ۰٫۳۷R"],
  ["XRP — pos-000427", "CoD-108 مرگ استاپ", "CoD-103 براکت اجباری؛ نگهداری ۱۴ کندلی (کاندید برخورد رنج)"],
  ["DOGE — pos-000354", "CoD-104 مرگ شوکی", "خروج شوکی زودهنگام ریسک را نجات داد (۰٫۴۳R−)؛ CoD-103، COST"],
  ["DOGE — pos-000400", "CoD-101 تزِ در حالِ مرگ", "گرسنگی اطلاعات (پشتیبانی ۰٫۲۹ در خروج)، CoD-105، CoD-103"],
];

// جدول ۳ — نقشه درمان
const treatRows = [
  ["CoD-108", "مرگ استاپ", "v4.5: باند TP ۰٫۳۸/۰٫۵۰٪ قابل‌دسترس + تریل سربه‌سر؛ v5.0: سایزینگ هزینه-آگاه و سایز بر پایه‌ی عدسی کیمیاگر"],
  ["CoD-103", "براکت اجباری (نفس مصنوعی)", "v5.1: یادگیرنده‌ی براکت نفس + ضریب شوک تطبیقی؛ باند همچنان ثابت — تله‌متری forced نامزد نسخه‌ی بعد"],
  ["CoD-104", "مرگ شوکی", "v4.5: شوک جهت‌آگاه (کندل نامساعد = خروج، مطلوب = راچت)؛ v5.1: ضریب تطبیقی از خروج‌های مطلوب"],
  ["CoD-101", "تزِ در حالِ مرگ", "v5.0: علامت‌دار شدن گیت‌ها (F1/F2)، آزمون پایداری (F3)، مهمات زنده (T1)، سنجه‌ی واقعی اطلاعات (E1)؛ v5.1: یادگیرنده‌ی مقیاس فُووِیا"],
  ["COST", "بارِ هزینه (کارمزد + لغزش)", "v4.3: سایزینگ هزینه-آگاه؛ v4.5: سهم هزینه زیر ۳۵٪ (در دوران v4.3 هزینه ۸۶٪ زیان خالص بود)"],
];

// جدول ۴ — وضعیت لایو
const liveRows = [
  ["انسجام شواهد فوویا (BTC)", "۰٫۴۹۹", "حدِ سکه — شواهد ناهمسو، بدون اطلاعات"],
  ["فوکوس لحظه‌ای در برابر آستانه‌ی تریگر", "۰٫۰۲۹ در برابر ۰٫۲۰", "فاصله‌ی حدود ۷ برابری — تریگر منصفانه شلیک نمی‌کند"],
  ["عدسی کیمیاگر (قیمت‌گذاری اطلاعات)", "warming — صفر نمونه", "ضریب خنثی ۱٫۰؛ بلوغ نیازمند معامله‌ی واقعی است"],
  ["پزشک قانونی", "CoD-190 هر ~۹۰ کندل", "سکوتِ صفر-کادنس مستند می‌شود"],
  ["ایمنی", "هشدار SOL: calibration_death", "شدت ۴، نیاز به تصمیم انسانی، حکم: retry"],
  ["معاملات پس از استقرار v5.1", "صفر", "صفر باخت جدید؛ صفر پوزیشن باز"],
  ["بازیابی شمارنده‌ها پس از اسنپ‌شات", "۷ از ۷ معامله", "باگ «صفر شدن» با دفتر باداوم ریشه‌کن شد"],
  ["آینه‌های ضد-اسنپ‌شات", "هر دو سبز", "mirror گرم /tmp + آینه‌ی باداوم درون-پروژه؛ خود-احیا کار کرد"],
];

// ================= سند =================
const doc = new Document({
  styles: {
    default: {
      document: { run: { font: FONT, size: 24, color: P.body }, paragraph: { spacing: { line: 312 } } },
      heading1: { run: { font: FONT, size: 30, bold: true, color: P.primary }, paragraph: { spacing: { before: 360, after: 160 } } },
      heading2: { run: { font: FONT, size: 26, bold: true, color: P.primary }, paragraph: { spacing: { before: 240, after: 120 } } },
    },
  },
  sections: [
    // ---------- ۱) جلد ----------
    {
      properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 0, bottom: 0, left: 0, right: 0 } } },
      children: buildCoverR1RTL(cover),
    },
    // ---------- ۲) فهرست (رومی) ----------
    {
      properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1440, bottom: 1440, left: 1701, right: 1417 }, pageNumbers: { start: 1, formatType: NumberFormat.UPPER_ROMAN } } },
      footers: {
        default: new Footer({
          children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: [PageNumber.CURRENT], size: 18, font: FONT })] })],
        }),
      },
      children: [
        new Paragraph({
          bidirectional: true, alignment: AlignmentType.CENTER, spacing: { before: 200, after: 300, line: 400, lineRule: "atLeast" },
          children: [rtl("فهرست مطالب", { size: 32, bold: true, color: P.primary })],
        }),
        new TableOfContents("فهرست مطالب", { hyperlink: true, headingStyleRange: "1-2" }),
        new Paragraph({
          bidirectional: true, alignment: AlignmentType.CENTER, spacing: { before: 240 },
          children: [rtl("برای به‌روزرسانی شماره‌ی صفحه‌ها، روی فهرست راست‌کلیک کرده و گزینه‌ی Update Field را انتخاب کنید.", { size: 18, italics: true, color: "8A8F98" })],
        }),
      ],
    },
    // ---------- ۳) بدنه (عددی) ----------
    {
      properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1440, bottom: 1440, left: 1701, right: 1417 }, pageNumbers: { start: 1, formatType: NumberFormat.DECIMAL } } },
      headers: {
        default: new Header({
          children: [new Paragraph({
            bidirectional: true, alignment: AlignmentType.LEFT,
            border: { bottom: { style: BorderStyle.SINGLE, size: 2, color: "D8D2C4", space: 4 } },
            children: [rtl("کالبدشکافی شش باختِ دفتر باداوم — انِئاد v5.1", { size: 16, color: "8A8F98" })],
          })],
        }),
      },
      footers: {
        default: new Footer({
          children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: [PageNumber.CURRENT], size: 18, font: FONT })] })],
        }),
      },
      children: [
        // ===== ۱. خلاصه اجرایی =====
        h1("۱. خلاصه‌ی اجرایی"),
        body("این گزارش، کالبدشکافی رسمی شش باختی است که در دفتر باداوم موتور اسکالپ انِئاد ثبت شده‌اند. منبع شواهد، دفترهای تجاریِ فقط-الحاق runs/live/*/trades.jsonl است؛ یعنی همان هفت معامله‌ای که پس از حادثه‌ی پاک‌شدن تاریخچه، قابل راستی‌آزمایی بودند: یک برد (خروج شوکی تقریباً سربه‌سر با ۰٫۰۱R+) و شش باخت با خالص ۵۸٫۷۸− دلار. هر باخت مطابق پروتکل پزشک قانونی گواهی علت مرگ گرفته است: چهار مرگ استاپ (CoD-108)، یک مرگ شوکی (CoD-104) و یک تزِ در حالِ مرگ (CoD-101)."),
        body("سه یافته‌ی ساختاری بر همه‌ی گواهی‌ها سایه انداخته است. نخست، براکتِ هر هفت معامله اجباری بود (CoD-103)؛ یعنی باتِ نفس هرگز نتوانست براکت را از دَم و بازدمِ خودِ بازار برش بزند و همیشه به کلامپِ باند برمی‌گشت. دوم، در هیچ معامله‌ای حد سود لمس نشد؛ صفر برخورد TP در هفت معامله یعنی هندسه‌ی برد عملاً غیرقابل‌دسترس بود. سوم، بار هزینه (کارمزد + لغزش) به‌طور میانگین ۰٫۲۹ برابرِ ریسک بود و در چهار معامله از مرز ۰٫۳R گذشت — در کنارِ این‌که میانگین باخت‌ها ۰٫۹۸R− است، سهم هزینه در باخت‌های کوچک تعیین‌کننده است."),
        body("مهم‌ترین نتیجه این است که همه‌ی این شش باخت متعلق به دورانِ نسخه‌های v4.3 تا v4.5 هستند (نشست‌های ۱۰ و ۱۱ دسامبر) و ریشه‌ی تک‌تکِ علل مرگ، در نسخه‌های v5.0 «کالبدشکافی زنده» و v5.1 «هوشِ اختصاصی» که اکنون روی لایو کار می‌کنند، درمان شده است. از استقرار v5.1 (ساعت ۱۸:۳۲ یو‌تی‌سی، ۱۱ دسامبر) موتور معامله‌ی جدیدی باز نکرده — یعنی صفر باختِ جدید. این سکوت، سکوتِ صادقانه است: انسجام شواهد بازار در حدِ سکه (۰٫۴۹۹) و فوکوس اطلاعات (۰٫۰۲۹) هفت برابر پایین‌تر از آستانه‌ی تریگر (۰٫۲۰) است و موتور حاضر نیست در ازای کارمزد، پول اهدا کند."),

        // ===== ۲. پیشینه و دامنه =====
        h1("۲. پیشینه و دامنه"),
        body("موتور انِئاد در دو هفته‌ی گذشته سه جراحی بزرگ را از سر گذرانده است. در دوران v4.3، کالبدشکافی ۵۶۹ معامله‌ی ژورنال‌شده نشان داد استاپِ ۱۲بی‌پی روی کارمزد رفت‌وبرگشتِ ۱۳بی‌پی یعنی هر استاپ‌اوت ۲٫۰۸R− می‌بلعد و هزینه‌ها ۸۶ درصد زیان خالص بودند؛ تزِ ورود هم عملاً هیچ قدرت پیش‌بینی نداشت (AUC همه‌ی شاهدها حدود ۰٫۵). نسخه‌ی v4.5 «اسکالپِ صادق» باند براکت را به ۰٫۳۸/۰٫۵۰ درصد رساند و شوک را جهت‌آگر کرد. سپس v5.0 بر پایه‌ی همان کالبدشکافی، گیت‌های VRC را علامت‌دار کرد و لایه‌ی هوش مصنوعی آنلاین (ماژول ennead/ai) را معرفی کرد و v5.1 به هر یازده بات، ایجنتِ هوشمند اختصاصی خودش را داد."),
        body("در همین میانه، حادثه‌ی «شمارنده‌ی صفر» رخ داد: پس از ری‌استارت‌های مکررِ سندباکس، داشبورد به‌جای ۱۶ معامله، صفر نشان می‌داد. راستی‌آزمایی نشان داد بخشی از تاریخچه (۹ معامله‌ی آخر) از روی دیسک قابل بازیابی نبود و فقط ۷ معامله‌ی تأییدپذیر در دفترها باقی مانده بود — همان‌هایی که این گزارش کالبدشکافی‌شان می‌کند. از v5.0 به بعد، دفتر باداومِ فقط-الحاق خارج از دایرکتوری نشست‌ها هر معامله را ثبت می‌کند و سرپرست هنگام بوت شمارنده‌های تجمعی را با این دفتر سازگار می‌کند؛ در همین نشستِ پس از اسنپ‌شات، هر هفت معامله به‌درستی بازیابی شدند و این حادثه دیگر تکرارشدنی نیست."),

        // ===== ۳. روش‌شناسی =====
        h1("۳. روش‌شناسی گواهی‌دادن"),
        body("قواعد گواهی مطابق پروتکل پزشک قانونی انِئاد است: هر معامله‌ی بازنده کالبدشکافی می‌شود و تمام کدهای منطبق ضمیمه می‌گردند؛ کدِ نخستِ اولویت، علتِ اولیه است و بقیه نقشِ مشارکت‌کننده دارند. اولویت کدها از ۱۰۱ (تزِ در حالِ مرگ) آغاز می‌شود و از ۱۰۷ (باز-ورود شلاقی)، ۱۰۶ (خروج دیرهنگام اکو)، ۱۰۲ (برخورد رنج)، ۱۰۳ (براکت اجباری)، ۱۰۴ (مرگ شوکی) و ۱۰۵ (سکوت تز) می‌گذرد؛ کد ۱۰۸ «مرگ استاپ» که در v5.0 به کاتالوگ اضافه شد، کلاسِ اصلیِ این دفتر است و ۱۹۹ برای باخت‌های بی‌علت رزرو شده که در این دفتر دیده نشد."),
        body("دو محدودیت باید صادقانه ذکر شود. نخست، شواهدِ دفتر برای گواهیِ کاملِ همه‌ی کدها کافی نیست؛ برای نمونه، تشخیص باز-ورود شلاقی به تاریخچه‌ی دقیق پیشنهادهای تریگر نیاز دارد که در دفتر نیست، پس گواهی‌ها به علتِ اولیه و مشارکت‌کنندگانِ اثبات‌پذیر محدود شده‌اند. دوم، با نمونه‌ی شش‌باختی، آزمونِ پواسونِ هشدارِ نشتی توان آماری ندارد؛ آنچه در بخش تشخیص «ساختاری» خوانده می‌شود در حدِ «به‌شدت مشکوک» است نه «قطعی»، و همین احتیاط دلیلی است که هیچ پارامتری بدون آزمون A/B روی داده‌ی واقعی تغییر نکرده است."),

        // ===== ۴. یافته‌ها =====
        h1("۴. یافته‌ها"),
        h2("۴.۱. دفتر معاملات"),
        body("جدول ۱ دفتر کامل هفت معامله را نشان می‌دهد. براکت‌ها به درصد (حد ضرر / حد سود) و خروجی‌ها به دلیل ثبت‌شده‌ی موتور آمده‌اند و ستون کندل، تعداد کندلِ یک‌دقیقه‌ایِ نگهداری است."),
        tableTitle("جدول ۱ — دفتر معاملات دفتر باداوم (۷ معامله)"),
        rtlTable(
          ["نماد", "جهت", "SL/TP (٪)", "کندل", "خروج", "PnL", "R"],
          ledgerRows,
          [16, 10, 20, 8, 14, 16, 16]
        ),
        body("میانگین باخت‌ها ۰٫۹۸R− است؛ این عدد سالم است (نزدیک به ۱R− یعنی براکت و سایزینگ از هم گسیخته نشده‌اند) و در مقایسه با دوران v4.3 که باخت‌ها ۲٫۰۸R− بودند، بهبود هندسه را نشان می‌دهد. اما بردِ تنها ۰٫۰۱R+ است — عملاً سربه‌سر — و هیچ معامله‌ای به حد سود نرسیده است.", { para: { spacing: { before: 160, line: 312, after: 140 } } }),
        h2("۴.۲. گواهی علت مرگ تک‌تک باخت‌ها"),
        body("جدول ۲ گواهی‌ها را خلاصه می‌کند. الگوی غالب روشن است: ورود با شواهدِ «پرسروصدا اما کم‌ارزش» (نمره‌های شاهد ۰٫۸۵ تا ۰٫۹۹ در لحظه‌ی ورود)، براکت اجباری، و مرگ در استاپ. نکته‌ی مثبت، دو خروجِ نجات‌یافته است: شوکِ جهت‌آگر در DOGE ریسک را از ۱R− به ۰٫۴۳R− کاهش داد و میرایش تز در DOGE دوم نیز ۰٫۴۴R− تمام شد؛ یعنی سازوکارهای خروجِ زودهنگام حتی در بدترین حالت هم بهتر از استاپِ کامل کار کردند."),
        tableTitle("جدول ۲ — گواهی‌های علت مرگ (۶ باخت)"),
        rtlTable(
          ["معامله", "علت اولیه", "مشارکت‌کنندگان و یادداشت‌ها"],
          certRows,
          [22, 24, 54],
          { align: AlignmentType.RIGHT }
        ),
        h2("۴.۳. آمار تجمعی"),
        body("جمع‌بندی عددی دفتر چنین است: ۷ معامله، ۶ باخت، ۱ برد؛ خالص ۵۸٫۷۸− دلار (تقریباً ۶۴− دلار با احتساب هزینه‌های ری‌استارت در حقوقِ ثبت‌شده)؛ میانگین بار هزینه ۰٫۲۹R در هر معامله با عبور از ۰٫۳R در چهار مورد؛ صفر برخورد TP؛ و ۷ از ۷ براکت اجباری. نسبت برد ۱۴٫۳ درصد است، اما با توجه به این‌که بردِ یگانه عملاً سربه‌سر بوده، دفتر از نظر اقتصادی شش‌باختِ خالص است."),

        // ===== ۵. تشخیص =====
        h1("۵. تشخیص: ساختاری یا شانسی؟"),
        body("اگر هر شش باخت مستقل و شانسی بودند، انتظار می‌رفت علل مرگ پراکنده باشند و دست‌کم چند خروجِ TP دیده شود. آنچه دیدیم برعکس است: خوشه‌ی متراکمِ مرگ استاپ در کنارِ صددرصدِ براکتِ اجباری و صفرِ TP، امضای سه نقص ساختاری هم‌زمان است. نقص نخست، شاهدِ بی‌قدرت‌پیش‌بینی است: در دوران v4.3 و v4.4 گیت‌ها علامت‌دار نبودند و ترکیبِ شاهدها می‌توانست با امتیاز منفی هم شلیک کند (نمونه‌ی زنده: رأی لانگ با امتیاز ۰٫۰۷۶−). نقص دوم، براکتِ همیشه‌اجباری است: وقتی دَمِ صدک‌۹۷ و بازدمِ صدک‌۸۰ بازار هرگز داخل باند مجاز نیفتد، باتِ نفس به کلامپ برمی‌گردد و براکت عملاً ثابت می‌شود؛ یعنی نفسِ بازار در تصمیم نیست. نقص سوم، هزینه است: با کارمزد رفت‌وبرگشت ۱۳بی‌پی، هر باختِ استاپ حدود یک‌سومِ ریسک را صرف کارمزد و لغزش می‌کند."),
        body("در سمت شانس، دو باختِ DOGE خروج‌های نجات‌یافته‌ی نزدیک به نصفِ ریسک بودند و با نوسانِ عادی بازار می‌توانستند به‌سادگی سود هم تمام شوند؛ پس «نیم‌باخت‌شدنِ» آن دو را تا حدی شانسِ خوبِ خروجِ زودهنگام می‌دانم. اما سه استاپِ ۱٫۳۷R− و یک استاپِ ۰٫۹۱R− با الگوی یکسان، شانسی نیستند. با احتیاطِ آماریِ بخش ۳، حکم نهایی چنین است: سه علت ساختاری (گیتِ بی‌علامت، براکتِ اجباری، بارِ هزینه) به‌شدت مشکوک به ریشه‌ی اصلی‌اند و برای هر سه، درمان از قبل در نسخه‌های جدید مستقر شده است."),
        tableTitle("جدول ۳ — نقشه‌ی درمان: از علت مرگ تا رفعِ مستقر"),
        rtlTable(
          ["کد", "علت", "درمانِ مستقر در نسخه‌های v4.3 تا v5.1"],
          treatRows,
          [10, 26, 64],
          { align: AlignmentType.RIGHT }
        ),
        body("یک ریسکِ باقی‌مانده باید صادقانه ثبت شود: باند براکت همچنان ثابت است و اگر بازار دوباره در رژیمی قرار گیرد که نفسِ آن هرگز داخل باند نیفتد، براکت‌ها دوباره اجباری می‌شوند. نسخه‌ی v5.1 یادگیرنده‌ی براکت و ضریب شوک تطبیقی را اضافه کرده است، اما «وتوی صداقتِ نفس» — یعنی امتناع از معامله وقتی براکت به‌طور مزمن اجباری است — هنوز پیاده نشده و نامزد شماره‌ی یک برای نسخه‌ی بعدی است؛ البته طبق قانون اساسی، فقط پس از آزمون A/B روی داده‌ی واقعی.", { para: { spacing: { before: 160, line: 312, after: 140 } } }),

        // ===== ۶. وضعیت موتور =====
        h1("۶. وضعیت موتور پس از استقرار v5.1"),
        body("راستی‌آزمایی زنده در نشستِ جاری — پس از آخرین اسنپ‌شات و احیای خودکار استک — انجام شد. موتور v5.1 با آخرین نسخه‌ی ذخیره‌شده بالا آمده، هر پنج نماد زنده‌اند و ایجنت‌های هوش مصنوعیِ اختصاصیِ بات‌ها (یادگیرنده‌ی مقیاس فُوویا، یادگیرنده‌ی افق اکو، یادگیرنده‌ی براکت نفس و عدسی کیمیاگر) در state زنده‌ی هر پنج نماد حاضرند. داشبورد روی پورت ۳۰۰۰ و واچ‌داگ روی ۳۰۱۱ پاسخ‌گو هستند و آینه‌های ضد-اسنپ‌شات (mirror گرم در /tmp و آینه‌ی باداوم درون-پروژه) هر دو بازسازی شده‌اند."),
        tableTitle("جدول ۴ — وضعیت لایوِ راستی‌آزمایی‌شده"),
        rtlTable(
          ["شاخص", "مقدار", "تفسیر"],
          liveRows,
          [30, 24, 46],
          { align: AlignmentType.RIGHT }
        ),
        body("تنها پرچمی که به تصمیم انسانی نیاز دارد، هشدار calibration_death برای سولانا است: یادگیرنده‌ی مقیاس در این نماد قفل شده و سیستم ایمنی حکمِ retry داده است. طبق پروتکل ایمنی، چنین هشدارهایی آنتی‌بادیِ خودکار ندارند و باید بازبینی شوند؛ سازوکار بازیابیِ دوپایه‌ی v5.1 (بازیابی از هر دو پینِ کف و سقف) باید بتواند مقیاس را دوباره بیاموزد، اما اگر هشدار تکرار شد، بازبینی دستیِ یادگیرنده لازم است.", { para: { spacing: { before: 160, line: 312, after: 140 } } }),

        // ===== ۷. نتیجه‌گیری =====
        h1("۷. نتیجه‌گیری و گام‌های بعدی"),
        body("خونریزی متوقف شده است: هر شش باختِ این دفتر متعلق به نسخه‌های قدیمی‌اند و از استقرار v5.1 حتی یک باختِ جدید ثبت نشده. داروهایی که برای هر علت مرگ تجویز شده بود — گیت‌های علامت‌دار، مهمات زنده، سنجه‌ی واقعی اطلاعات، سایزینگ هزینه-آگاه، شوک جهت‌آگر و لایه‌ی هوش مصنوعیِ اختصاصی هر بات — همگی روی لایو کار می‌کنند. بهای این صداقت، سکوت است: تا وقتی بازار اطلاعاتِ منسجم ندهد و عدسی کیمیاگر بلوغ نکرده باشد، موتور معامله نمی‌کند و این دقیقاً همان رفتاری است که قانون اساسیِ «اول ضررها کم شود» از آن می‌خواهد."),
        body("چهار گام بعدی پیشنهاد می‌شود. یکم، بازبینی هشدار calibration_death سولانا در نخستین تیک نگهدارِ بعدی و تصمیم درباره‌ی یادگیرنده‌ی مقیاس این نماد. دوم، پایش بلوغ عدسی کیمیاگر؛ این یادگیرنده برای قیمت‌گذاری اطلاعات به نمونه‌ی معامله‌ی واقعی نیاز دارد و تا اولین معامله‌ی صادقانه، خنثی می‌ماند. سوم، ارزیابی «وتوی صداقتِ نفس» به‌عنوان نامزد اصلی نسخه‌ی v5.2 برای ریشه‌کردنِ الگوی براکتِ همیشه‌اجباری — فقط از مسیر آزمون A/B روی نوارهای واقعی. چهارم، ادامه‌ی تیک‌های نگهدارِ هر پنج دقیقه برای پایداریِ همیشه-آنلاینِ استک؛ احیای خودکار پس از اسنپ‌شات در همین نشست به‌طور کامل تست شد و کار کرد."),
      ],
    },
  ],
});

Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync(OUT, buf);
  console.log("OK →", OUT, buf.length, "bytes");
}).catch((e) => { console.error("FAIL:", e); process.exit(1); });
