/* ENNEAD v4.3 autopsy report — Persian RTL DOCX (docx-js).
 * Cover: R1 recipe (design-system.md) adapted for RTL.
 * Fonts: Tahoma (universal Persian rendering), Latin digits.
 */
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell,
  AlignmentType, HeadingLevel, BorderStyle, WidthType, ShadingType,
  Footer, PageNumber, VerticalAlign, TableLayoutType,
} = require("docx");
const fs = require("fs");

/* ---------- palette (dark-tech, matches dashboard) ---------- */
const P = {
  bg: "FFFFFF", title: "0B0E14", subtitle: "3A4356", meta: "5C6577",
  accent: "B8860B", body: "1C2430", line: "C9D2E0",
  good: "1E7A4F", bad: "B03028", head: "F4F6FA",
};

/* ---------- RTL helpers ---------- */
const FA = { ascii: "Tahoma", hAnsi: "Tahoma", cs: "Tahoma", eastAsia: "Tahoma" };
function run(text, opts = {}) {
  return new TextRun(Object.assign({
    text, rightToLeft: true, font: FA,
    size: opts.size || 22, sizeComplexScript: opts.size || 22,
    color: opts.color || P.body, bold: !!opts.bold,
  }, opts.extra || {}));
}
function para(children, opts = {}) {
  const kids = Array.isArray(children) ? children : [children];
  return new Paragraph(Object.assign({
    bidirectional: true,
    alignment: opts.align || AlignmentType.JUSTIFIED,
    spacing: Object.assign({ line: 312, after: 120 }, opts.spacing || {}),
    children: kids,
  }, opts.para || {}));
}
function heading(text, level) {
  const H = { 1: HeadingLevel.HEADING_1, 2: HeadingLevel.HEADING_2 }[level];
  return new Paragraph({
    heading: H, bidirectional: true, alignment: AlignmentType.RIGHT,
    spacing: { before: level === 1 ? 320 : 220, after: 140, line: 312 },
    children: [run(text, { size: level === 1 ? 30 : 25, bold: true, color: P.title })],
  });
}
function body(text, opts = {}) { return para(run(text, opts), opts); }

/* ---------- table helper (RTL) ---------- */
function cell(content, opts = {}) {
  const kids = (Array.isArray(content) ? content : [content]);
  return new TableCell({
    children: [new Paragraph({
      bidirectional: true,
      alignment: opts.align || AlignmentType.RIGHT,
      spacing: { line: 276, before: 40, after: 40 },
      children: kids,
    })],
    shading: opts.fill ? { type: ShadingType.CLEAR, fill: opts.fill, color: "auto" } : undefined,
    verticalAlign: VerticalAlign.CENTER,
    width: opts.w ? { size: opts.w, type: WidthType.PERCENTAGE } : undefined,
    margins: { top: 60, bottom: 60, left: 100, right: 100 },
  });
}
function table(headerCells, rows, widths) {
  return new Table({
    visuallyRightToLeft: true,
    layout: TableLayoutType.FIXED,
    width: { size: 100, type: WidthType.PERCENTAGE },
    rows: [
      new TableRow({
        tableHeader: true, cantSplit: true,
        children: headerCells.map((h, i) => cell(
          run(h, { bold: true, size: 20, color: P.title }),
          { fill: P.head, align: AlignmentType.CENTER, w: widths ? widths[i] : undefined })),
      }),
      ...rows.map((r) => new TableRow({
        cantSplit: true,
        children: r.map((c, i) => {
          const o = typeof c === "object" && c.t !== undefined ? c : { t: String(c) };
          return cell(run(o.t, { size: 20, color: o.color || P.body, bold: !!o.b }),
            { align: o.align || AlignmentType.CENTER, w: widths ? widths[i] : undefined });
        }),
      })),
    ],
  });
}
const tblTitle = (t) => new Paragraph({
  bidirectional: true, alignment: AlignmentType.RIGHT, keepNext: true,
  spacing: { before: 160, after: 80, line: 300 },
  children: [run(t, { size: 21, bold: true, color: P.subtitle })],
});

/* ---------- cover (R1 adapted RTL) ---------- */
function cover() {
  const padR = 1100, padL = 700;
  const accentRight = { style: BorderStyle.SINGLE, size: 8, color: P.accent, space: 12 };
  const t = (text, o = {}) => new Paragraph({
    bidirectional: true, alignment: AlignmentType.RIGHT,
    indent: { right: o.noIndent ? 0 : padR + (o.extra || 0), left: padL },
    spacing: { after: o.after != null ? o.after : 120, line: o.line || 312, lineRule: "atLeast" },
    border: o.border,
    children: [run(text, { size: o.size || 22, bold: !!o.bold, color: o.color || P.body })],
  });
  return [
    new Paragraph({ spacing: { before: 2600 } }),
    t("ENNEAD AUTOPSY REPORT v4.3", {
      size: 17, color: P.accent, after: 560, noIndent: true,
      border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: P.accent, space: 8 } },
    }),
    t("کالبدشکافی ۵۶۴ معامله و جراحی هزینه‌ی موتور انِئاد", { size: 44, bold: true, color: P.title, line: 1080, after: 200 }),
    t("چرا ۸۱٪ معاملات ضررده بودند، سه ریشه‌ی ساختاری، و ارتقا به v4.3", { size: 24, color: P.subtitle, after: 900 }),
    t("دامنه: همه‌ی نشست‌های درایو-لایو — ۵ نماد (BTC, ETH, SOL, XRP, DOGE)", { size: 22, color: P.meta, border: accentRight, extra: 200 }),
    t("روش: طبقه‌بندی CoD به سبک ICD + اقتصاد هزینه + آزمون پواسون", { size: 22, color: P.meta, border: accentRight, extra: 200 }),
    t("تاریخ: ۱۱ دسامبر ۲۰۲۶ — نسخه‌ی موتور: v4.3 (1.1.0)", { size: 22, color: P.meta, border: accentRight, extra: 200, after: 400 }),
    new Paragraph({ spacing: { before: 2900 } }),
    new Paragraph({
      bidirectional: true, alignment: AlignmentType.RIGHT,
      indent: { right: padR, left: padL },
      border: { top: { style: BorderStyle.SINGLE, size: 2, color: P.accent, space: 8 } },
      spacing: { before: 200 },
      children: [
        run("موتور کاغذی انِئاد — گزارش داخلی عملیات", { size: 16, color: P.meta }),
        run("        ", { size: 16 }),
        run("PAPER ONLY", { size: 16, color: P.accent }),
      ],
    }),
  ];
}

/* ---------- body ---------- */
const bodyChildren = [];

bodyChildren.push(heading("۱. خلاصه‌ی مدیریتی", 1));
bodyChildren.push(body(
  "کالبدشکافی کامل ۵۶۴ معامله‌ی بسته‌شده‌ی موتور انِئاد در همه‌ی نشست‌های درایو-لایو (۵ نماد، ۹ و ۱۰ دسامبر ۲۰۲۶) انجام شد. نتیجه‌ی کلی: تنها ۱۹٪ معاملات برنده بودند و زیان خالص ۱۱٬۶۲۲ دلار روی حساب‌های کاغذی ۱۰هزار-دلاری ثبت شد. نکته‌ی کلیدی این گزارش آن است که سهم عوارض معاملاتی (کارمزد + اسلیپیج) از کل زیان، ۸۵٪ بود — یعنی مشکل اصلی «جهت‌گیریِ اشتباه بازار» نبود؛ مشکل، اقتصادِ معامله بود: براکت‌هایی نازک‌تر از عوارض صرافی و سایزینگی که هزینه را اصلاً نمی‌دید."));
bodyChildren.push(tblTitle("جدول ۱ — تصویر کلی کارنامه (۵۶۴ معامله)"));
bodyChildren.push(table(
  ["شاخص", "مقدار", "شاخص", "مقدار"],
  [
    ["کل معاملات", "۵۶۴", "وین‌ریت", { t: "۱۹٫۰٪", color: P.bad, b: true }],
    ["سود ناخالص", { t: "+۹۶۷ دلار", color: P.good }, "زیان ناخالص", { t: "−۱۲٬۵۸۹ دلار", color: P.bad }],
    ["میانگین برد", "+۹٫۰ دلار", "میانگین باخت", { t: "−۲۷٫۶ دلار", color: P.bad }],
    ["کارمزد کل", "۷٬۶۴۱ دلار", "اسلیپیج کل", "۲٬۲۹۲ دلار"],
    [{ t: "سهم هزینه از زیان", b: true }, { t: "۸۵٪", color: P.bad, b: true }, "زیان‌های فراتر از ۱٫۵R", "۲۸۴ معامله"],
  ],
  [28, 22, 28, 22]));

bodyChildren.push(heading("۲. سه ریشه‌ی ساختاری ضرر", 1));
bodyChildren.push(heading("۲٫۱. سایزینگِ کور به هزینه (AUTOPSY-C1)", 2));
bodyChildren.push(body(
  "فرمول سایزینگ، مقدار پوزیشن را فقط بر فاصله‌ی حد ضرر بست می‌داد و عوارض رفت‌وبرگشت (تیکر ۵ + اسلیپیج ۱٫۵ = ۱۳ بی‌پی‌اس در دو پر) را نادیده می‌گرفت. نتیجه: عوارض به‌طور میانگین ۱۰۳٫۶٪ ریسکِ تعریف‌شده را می‌خورد؛ ۴۱۷ باخت از ۴۵۷ باخت «غالب‌به‌هزینه» بودند و استاپ‌اوت‌ها به جای ۱R، میانگین ۱٫۸۵R ضرر می‌زدند. اصلاح: در v4.3 فاصله‌ی استاپ + عوارضِ رفت‌وبرگشت با هم در بودجه‌ی ۱R جای می‌گیرند؛ شمارش وارونه روی همان ۵۶۴ معامله نشان می‌دهد فقط همین یک اصلاح، زیان را از ۱۱٬۶۲۱ به ۵٬۳۴۴ دلار (بهبود ۵۴٪) کاهش می‌داد و بدترین معامله از ۱۰۴− به ۴۷− دلار می‌رسید."));
bodyChildren.push(heading("۲٫۲. براکتِ نازک‌تر از عوارض صرافی (AUTOPSY-C2)", 2));
bodyChildren.push(body(
  "نفسِ طبیعیِ بازارِ ۱دقیقه‌ای (صدک ۹۷ دَم ≈ ۱۲ بی‌پی‌اس) از عوارض رفت‌وبرگشت (۱۳ بی‌پی‌اس) کمتر است؛ به همین دلیل تقریباً همه‌ی براکت‌ها به کفِ باند کلمپ می‌شدند (گواهی CoD-103 برای ۲۲۲ باخت — هشدار پواسون با p≈۰). با حد سود ۲۲ بی‌پی‌ای و هزینه‌ی ۱۳ بی‌پی‌ای، برای سربه‌سر شدن وین‌ریت ~۷۳٪ لازم بود که عملاً ناممکن است. اصلاح: باند هزینه‌آگاه — کف SL از ۰٫۱۲٪ (و سپس ۰٫۳۵٪) به ۰٫۵۵٪ رسید (سهم عوارض = ۲۴٪)، کف TP به ۱٫۱۵٪؛ به‌علاوه «وتوی براکت هزینه‌محور»: اگر سهم عوارض از ۳۵٪ فاصله‌ی استاپ بیشتر باشد، معامله اصلاً باز نمی‌شود."));
bodyChildren.push(heading("۲٫۳. باز-ورودِ شلاقی پس از باخت (AUTOPSY-C3)", 2));
bodyChildren.push(body(
  "۹۷ باخت، باز-ورودِ هم‌سمت در ≤۸ کندلِ بعد از باختِ قبلی بودند (مجموع ۳٬۰۴۴− دلار، میانگین ۱٫۹−R؛ هشدار پواسون p=1e-8). موتور بلافاصله بعد از ضربه، چاقوی در حالِ افت را دوباره برمی‌داشت. اصلاح: کول‌داون ورود پس از باخت به ۸ کندل رسید (پس از برد همان ۴ کندل قبلی می‌ماند)."));

bodyChildren.push(heading("۳. دفتر نشتی‌ها — گواهی علت مرگ", 1));
bodyChildren.push(body(
  "هر باخت گواهی علت مرگ (CoD) گرفت؛ کدِ نخست = علت اولیه. سه کلاس غالب، همگی با هشدار پواسون «باگ ساختاری» همراه بودند — یعنی تکرارشان با شانس توضیح‌پذیر نبود:"));
bodyChildren.push(tblTitle("جدول ۲ — دفتر نشتی‌ها (علت اولیه‌ی ۴۵۷ باخت)"));
bodyChildren.push(table(
  ["کد", "نام", "تعداد", "زیان", "میانگین R", "هشدار پواسون"],
  [
    ["CoD-103", "نفسِ مصنوعی (براکت اجباری)", "۲۲۲", "−۷٬۴۰۸$", "−۱٫۸۵", { t: "p≈۰", color: P.bad, b: true }],
    ["CoD-101", "تشخیصِ کهنه (مرگ فوری تز)", "۱۳۸", "−۲٬۱۳۷$", "−۰٫۹۴", { t: "p≈۰", color: P.bad, b: true }],
    ["CoD-107", "بازگشتِ شلاقی", "۹۷", "−۳٬۰۴۴$", "−۱٫۹۰", { t: "p=1e-8", color: P.bad, b: true }],
  ],
  [12, 34, 10, 16, 14, 14]));
bodyChildren.push(body(
  "تفسیر: CoD-103 مستقیماً به ریشه‌ی C2 (باند نازک) وصل است؛ CoD-107 به C3؛ و CoD-101 (ورود بر اطلاعاتِ در حالِ مرگ) با بالا بردن آستانه‌ی کیفیت ورود (theta از ۰٫۳۸ به ۰٫۴۵) و آنتی‌بادی‌های ایمنی مهار شد. برای CoD-104 (مرگ شوکی) که پیش‌تر هیچ آنتی‌بادی‌ای نداشت، نسخه‌ی جدید R6 (shock_mult از ۲٫۵ به ۳٫۰) به کاتالوگ ایمنی افزوده شد."));

bodyChildren.push(heading("۴. اعتبارسنجی A/B/C/D روی کندل‌های واقعی", 1));
bodyChildren.push(body(
  "پس از اعمال اصلاحات، چهار پیکربندی روی ۲٬۰۰۰ کندلِ واقعیِ تازه‌ی هر پنج نماد (۳۵۰ کندل گرم‌کردن + ۲۷٫۵ ساعت معاملات زنده‌ی شبیه‌سازی‌شده) مسابقه داده شدند:"));
bodyChildren.push(tblTitle("جدول ۳ — نتیجه‌ی اعتبارسنجی (مجموع ۵ نماد)"));
bodyChildren.push(table(
  ["بازو", "پیکربندی", "معاملات", "وین‌ریت", "خالص", "کارمزد"],
  [
    ["A", "هندسه‌ی v4.2 (وضع موجود)", "۳۹", "۲۸٫۲٪", "−۱۱۱$", "۷۷$"],
    ["B", "هندسه‌ی v4.3 (باند ۰٫۵۵/۱٫۱۵)", "۲۶", "۳۴٫۶٪", "−۸۹$", "۳۸$"],
    [{ t: "C", b: true }, { t: "v4.3 + کیفیت (theta ۰٫۴۵)", b: true }, { t: "۳۶", b: true }, { t: "۳۸٫۹٪", b: true, color: P.good }, { t: "−۴۴$", b: true, color: P.good }, { t: "۵۳$", b: true }],
    ["D", "v4.3 روی کندل ۵دقیقه‌ای", "۷۹", "۲۶٫۶٪", { t: "−۲۵۵$", color: P.bad }, "۱۰۴$"],
  ],
  [8, 34, 12, 13, 16, 12]));
bodyChildren.push(body(
  "بازوی C برگزیده شد و به پروفایل لایو اعمال گردید. در آزمون دود نهایی (BTC، ۲۲ معامله) بدترین معامله دقیقاً ۱٫۰−R بسته شد — سقف ضرر حالا ریاضیاتی است، نه شانسی. صداقت آماری: در این پنجره‌ی زمانی هیچ بازویی لبه‌ی مثبتِ قطعی نشان نداد؛ v4.3 «صادق‌ترین و کم‌نشت‌ترین» پیکربندی است (ضررِ مقیاس‌پذیر، عوارضِ تقریباً نصف، وین‌ریتِ بالاتر)، نه تضمین سود. موتور کاغذی می‌ماند تا همین فرضیه‌ها زیر داده‌ی زنده سنجیده شوند."));

bodyChildren.push(heading("۵. تغییرات اعمال‌شده در v4.3", 1));
const changes = [
  "سایزینگ هزینه-آگاه در گیت‌کیپر: بدترین استاپ‌اوت با احتساب عوارض = دقیقاً ۱R.",
  "وتوی براکت هزینه‌محور (کلید جدید gatekeeper.max_cost_frac_of_risk = ۰٫۳۵).",
  "کول‌داون ورود پس از باخت: ۸ کندل (کلید جدید gatekeeper.loss_entry_cooldown_bars).",
  "باند تنفسی هزینه-آگاه: SL کف ۰٫۵۵٪ / TP کف ۱٫۱۵٪ / سقف TP ۲٫۰٪.",
  "آستانه‌ی کیفیت ورود: theta_hi از ۰٫۳۸ به ۰٫۴۵؛ کف کَدِنس از ۰٫۳۶ به ۰٫۴۲.",
  "آنتی‌بادی جدید R6 برای CoD-104 (shock_mult ۳٫۰) و هم‌راستاسازی R4 با کف ۰٫۵۵٪.",
  "نسخه‌ی موتور 1.1.0 + گزارش کامل در README (بخش v4.3).",
];
changes.forEach((c) => bodyChildren.push(para([
  run("•  ", { color: P.accent, bold: true, size: 22 }),
  run(c, { size: 22 }),
], { align: AlignmentType.RIGHT, spacing: { after: 80, line: 300 } })));

bodyChildren.push(heading("۶. وب‌سایت عمومی همیشه-آنلاین", 1));
bodyChildren.push(body(
  "نسخه‌ی عمومی داشبورد به‌صورت یک وب‌سایت زنده منتشر شد که خودش موتور انِئاد v4.3 را روی همان سرور اجرا می‌کند (کندل‌های واقعی ۱دقیقه‌ای از منابع عمومی بیننس/بای‌بیت، بدون هیچ کلید صرافی): آدرس: ennead-engine-stdz.zai-ai.site — امکانات: شش شاخص کلیدی، کارت‌های زنده‌ی پنج نماد با نمودار مینیاتوری، وضعیت لحظه‌ای پوزیشن‌ها (ورود/SL/TP/سود شناور)، ارکستر ده‌باتی، دفتر نشتی‌ها و گواهی‌های پزشک قانونی، آخرین معاملات و جریان رویدادها، همه فارسی و راست‌به‌چپ با به‌روزرسانی هر ۳ ثانیه. داشبورد محلی (Next.js روی پورت ۳۰۰۰ سندباکس) نیز پس از بازسازی وابستگی‌ها دوباره بالا آمد و هر دو موتور لایو محلی و ابری اکنون زنده‌اند؛ پشته‌ی چهار موتور کاغذی VRC هم توسط نگهبان احیا شد."));

/* ---------- document ---------- */
const doc = new Document({
  creator: "ENNEAD Ops",
  title: "ENNEAD v4.3 Autopsy Report",
  styles: {
    default: {
      document: {
        run: { font: FA, size: 22, color: P.body },
        paragraph: { spacing: { line: 312 } },
      },
    },
  },
  sections: [
    { properties: { page: { margin: { top: 0, bottom: 0, left: 0, right: 0 } } },
      children: cover() },
    {
      properties: {
        page: {
          margin: { top: 1300, bottom: 1300, left: 1500, right: 1500 },
          pageNumbers: { start: 1 },
        },
      },
      footers: {
        default: new Footer({
          children: [new Paragraph({
            bidirectional: true, alignment: AlignmentType.CENTER,
            children: [
              run("انِئاد v4.3 — گزارش کالبدشکافی  |  صفحه‌ی ", { size: 16, color: P.meta }),
              new TextRun({ children: [PageNumber.CURRENT], size: 16, color: P.meta, font: FA }),
            ],
          })],
        }),
      },
      children: bodyChildren,
    },
  ],
});

Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync("/home/z/my-project/download/ENNEAD-v4.3-Autopsy-Report.docx", buf);
  console.log("written:", buf.length, "bytes");
});
