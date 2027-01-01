// Copyright 2026 The Anveshi contributors
// SPDX-License-Identifier: MIT
// The look of the Comparative Fund Analysis. All text and numbers come from document.py, as sections with blocks.
// To change a colour or a size, change it here. To change a sentence, change it in document.py.

#let d = json(bytes(sys.inputs.data))
#let (a, b) = d.short

// ---------- Colours and text ----------
#let colours = (
  ink: rgb("#0E0F12"), gold: rgb("#FFC928"), soft: rgb("#A9ACB2"), line: rgb("#D9D6CE"),
  bronze: rgb("#8A6100"), coal: rgb("#25272D"), grey: rgb("#6B6E75"), paper: rgb("#F6F4EF"),
)
#let (ink, gold, soft, bronze, coal, grey, paper) = (colours.ink, colours.gold, colours.soft, colours.bronze, colours.coal, colours.grey, colours.paper)
#let light = colours.line
#let pair = (ink, gold)

#set document(title: d.title + ": " + d.names.join(" and "), author: "Anveshi", date: none)
#set text(font: "Inter", size: 9pt, fill: ink, lang: "en")
#set par(leading: 0.62em, spacing: 0.9em)
#show strong: set text(weight: 600)

#let big(size, body) = text(font: "Inter Display", size: size, weight: 600, body)
#let small-caps(body, fill: bronze) = text(size: 7pt, fill: fill, tracking: 0.5pt, weight: 600, upper(body))
#let breakable-address(t) = t.replace("/", "/\u{200B}").replace("%20", "%20\u{200B}").replace("-", "-\u{200B}")
#let two-digits(n) = if n < 10 { "0" + str(n) } else { str(n) }
#let size-of(t) = if t == "1fr" { 1fr } else { eval(t) }
#let decimal(x, digits) = {
  let t = str(calc.round(calc.abs(x), digits: digits))
  if digits > 0 {
    if not t.contains(".") { t += "." }
    while t.split(".").at(1).len() < digits { t += "0" }
  }
  if calc.round(x, digits: digits) < 0 { "−" + t } else { t }
}

// ---------- Small parts ----------
#let chart-title(block-data) = if "title" in block-data {
  block(below: 3mm, sticky: true, breakable: false)[
    #text(size: 9.5pt, weight: 600, block-data.title) \
    #text(size: 7.8pt, fill: grey, block-data.at("unit", default: ""))
  ]
}
#let legend(block-data) = if "legend" in block-data {
  block(below: 3mm, sticky: true, text(size: 7.5pt, fill: coal, block-data.legend.map(((colour, name)) => {
    box(width: 3mm, height: 3mm, fill: colours.at(colour), baseline: 0.5mm)
    h(1.3mm)
    name
  }).join(h(5mm))))
}
#let panel(title, body) = block(width: 100%, fill: paper, inset: 4mm, above: 5mm, below: 6mm, breakable: false, {
  small-caps(title)
  v(-1mm)
  text(size: 8.4pt, fill: coal, body)
})

// ---------- Tables ----------
#let draw-table(t) = {
  chart-title(t)
  let count = t.rows.len()
  let is-total(y) = t.at("total", default: false) and y == count
  block(above: 3mm, below: 4mm, table(
    columns: t.widths.map(size-of),
    stroke: none,
    inset: (x: 1.5mm, y: 1.55mm),
    fill: (_, y) => if y == 0 { ink } else if calc.even(y) { paper },
    align: (x, _) => if x in t.right { right + horizon } else { left + horizon },
    table.header(..t.head.map(h => text(size: 8pt, fill: white, weight: 600, h))),
    ..t.rows.enumerate().map(((i, row)) => row.enumerate().map(((j, cell)) => text(
      size: 8pt, weight: if j == 0 or is-total(i + 1) { 600 } else { 400 }, cell,
    ))).flatten()
  ))
}
#let draw-measures(t) = block(below: 4mm, table(
  columns: (1fr, 33mm, 33mm, 20mm),
  stroke: none,
  inset: (x: 1.5mm, y: 1.55mm),
  fill: (_, y) => if y == 0 { ink } else if calc.even(y) { paper },
  align: (x, _) => if x in (1, 2) { right + horizon } else { left + horizon },
  table.header(..t.head.map(h => text(size: 8pt, fill: white, weight: 600, h))),
  ..t.rows.map(((name, first, second, basis)) => (
    [#text(size: 8.2pt, weight: 600, name.at(0)) \ #text(size: 7.3pt, fill: grey, name.at(1))],
    text(size: 8.2pt, first), text(size: 8.2pt, second), text(size: 7.3pt, basis),
  )).flatten()
))

// ---------- Charts ----------
#let draw-bars(t) = {
  chart-title(t)
  legend(t)
  let most = calc.max(0.01, ..t.rows.map(r => calc.max(r.at(1), r.at(2))))
  for (name, first, second) in t.rows {
    block(height: 8.2mm, above: 0mm, below: 0mm, breakable: false, grid(
      columns: (t.label * 1mm, 1fr), align: horizon,
      text(size: 8pt, name),
      layout(area => {
        let full = area.width - 13mm
        for (value, colour, y) in ((first, ink, 0.9mm), (second, gold, 4mm)) {
          let long = calc.max(0, value) / most
          place(top + left, dy: y, rect(width: full * long, height: 2.8mm, fill: colour))
          place(top + left, dx: full * long + 1.2mm, dy: y + 0.25mm, text(size: 6.8pt, decimal(value, 1)))
        }
        box(height: 8.2mm)
      }),
    ))
  }
}
#let draw-columns(t) = {
  chart-title(t)
  legend(t)
  let height = t.height * 1mm
  let gap = t.gap
  let size = if t.groups.len() > 7 { 6.2pt } else { 6.8pt }
  layout(area => {
    let values = t.groups.map(g => g.at(1)).flatten().filter(v => v != none)
    let most = calc.max(0, ..values)
    let least = calc.min(0, ..values)
    let pad = 4mm
    let scale = (height - 2 * pad - 5mm) / calc.max(0.01, most - least)
    let zero = pad + most * scale
    let step = area.width / t.groups.len()
    let wide = step * (1 - gap) / 2
    box(width: 100%, height: height, {
      place(top + left, dy: zero, line(length: 100%, stroke: 0.5pt + grey))
      for (i, (name, group)) in t.groups.enumerate() {
        for (j, value) in group.enumerate() {
          if value == none { continue }
          let x = i * step + step * gap / 2 + j * wide
          let tall = calc.abs(value) * scale
          let y = if value >= 0 { zero - tall } else { zero }
          place(top + left, dx: x, dy: y, rect(width: wide * 0.92, height: tall, fill: pair.at(j)))
          let label-y = if value >= 0 { zero - tall - 3mm } else { zero + tall + 0.8mm }
          place(top + left, dx: x - 3mm, dy: label-y, box(width: wide * 0.92 + 6mm, align(center, text(size: size, decimal(value, t.digits)))))
        }
        place(bottom + left, dx: i * step, box(width: step, align(center, text(size: 7.2pt, fill: coal, name))))
      }
    })
  })
  v(1mm)
}
#let draw-lines(t) = {
  chart-title(t)
  let height = 62mm
  let (low, high) = (t.ticks.first().at(0), t.ticks.last().at(0))
  layout(area => {
    let left-pad = 17mm
    let wide = area.width - left-pad - 26mm
    let tall = height - 8mm
    let px(x) = left-pad + wide * (x - t.from) / (t.to - t.from)
    let py(y) = tall * (1 - (y - low) / (high - low))
    let years = range(calc.ceil(t.from), calc.floor(t.to) + 1)
    let skip = calc.max(1, calc.ceil(years.len() / 10))
    box(width: 100%, height: height, {
      for (value, name) in t.ticks {
        place(top + left, dx: left-pad, dy: py(value), line(length: wide, stroke: 0.4pt + light))
        place(top + left, dy: py(value) - 1.2mm, box(width: left-pad - 2mm, align(right, text(size: 6.8pt, fill: grey, name))))
      }
      for (i, year) in years.enumerate() {
        if calc.rem(i, skip) != 0 { continue }
        place(top + left, dx: px(year) - 5mm, dy: tall + 2mm, box(width: 10mm, align(center, text(size: 6.8pt, fill: grey, str(year)))))
      }
      let ends = t.series.map(s => py(s.at(2).last().at(1)))
      let closeness = 7mm - calc.abs((ends.at(0) - ends.at(1)) / 1mm) * 1mm
      for (i, (name, colour, points, final)) in t.series.enumerate() {
        let at = points.map(((x, y)) => (px(x), py(y)))
        place(top + left, curve(
          stroke: (paint: colours.at(colour), thickness: 1.9pt, join: "round", cap: "round"),
          curve.move(at.first()), ..at.slice(1).map(p => curve.line(p)),
        ))
        let (ex, ey) = at.last()
        place(top + left, dx: ex - 1mm, dy: ey - 1mm, circle(radius: 1mm, fill: colours.at(colour), stroke: 0.6pt + white))
        // Two labels must not touch each other: move the upper one up, and the lower one down.
        let other = ends.at(1 - i)
        let is-upper = ends.at(i) < other or (ends.at(i) == other and i == 0)
        let shift = if closeness > 0mm { if is-upper { -closeness / 2 } else { closeness / 2 } } else { 0mm }
        place(top + left, dx: ex + 2mm, dy: ey - 2.6mm + shift, text(size: 7.4pt)[#strong(name) \ #final])
      }
    })
  })
  v(1mm)
}
#let draw-scatter(t) = {
  chart-title(t)
  let (xs, ys) = (t.points.map(p => p.at(1)), t.points.map(p => p.at(2)))
  let edges(values) = {
    let middle = (calc.min(..values) + calc.max(..values)) / 2
    let half = calc.max(1, (calc.max(..values) - calc.min(..values)) * 1.2)
    (calc.floor(middle - half), calc.ceil(middle + half))
  }
  let (x0, x1) = edges(xs)
  let (y0, y1) = edges(ys)
  layout(area => box(width: 100%, height: 52mm, {
    let (left-pad, wide, tall) = (12mm, area.width - 16mm, 44mm)
    let px(x) = left-pad + wide * (x - x0) / (x1 - x0)
    let py(y) = tall * (1 - (y - y0) / (y1 - y0))
    let skip(from, to) = calc.max(1, calc.ceil((to - from) / 6))
    for y in range(y0, y1 + 1, step: skip(y0, y1)) {
      place(top + left, dx: left-pad, dy: py(y), line(length: wide, stroke: 0.4pt + light))
      place(top + left, dy: py(y) - 1.2mm, box(width: left-pad - 2mm, align(right, text(size: 6.8pt, fill: grey, decimal(y, 0)))))
    }
    for x in range(x0, x1 + 1, step: skip(x0, x1)) {
      place(top + left, dx: px(x) - 5mm, dy: tall + 1.6mm, box(width: 10mm, align(center, text(size: 6.8pt, fill: grey, decimal(x, 0)))))
    }
    place(top + left, dx: left-pad, dy: tall + 5.4mm, box(width: wide, align(center, text(size: 7pt, fill: coal)[Standard deviation])))
    for (i, (name, x, y)) in t.points.enumerate() {
      let is-right = px(x) > left-pad + wide * 0.62
      place(top + left, dx: px(x) - 2.2mm, dy: py(y) - 2.2mm, circle(radius: 2.2mm, fill: pair.at(i)))
      let label = block(fill: white, inset: (x: 1mm), width: 52mm, align(if is-right { right } else { left }, text(size: 7.6pt)[#strong(name) \ Return #decimal(y, 2), standard deviation #decimal(x, 2)]))
      place(top + left, dx: if is-right { px(x) - 55.2mm } else { px(x) + 3.2mm }, dy: py(y) - 2.8mm, label)
    }
  }))
  v(1mm)
}
#let draw-split(t) = {
  chart-title(t)
  for (name, colour, same, fresh, rest) in t.rows {
    let parts = ((same, gold, ink), (fresh, colours.at(colour), if colour == "ink" { white } else { ink }), (rest, light, grey)).filter(p => p.at(0) > 0.05)
    grid(columns: (36mm, 1fr), align: horizon, strong(text(size: 8.4pt, name)), grid(
      columns: parts.map(p => p.at(0) * 1fr),
      ..parts.map(((value, fill, ink-of)) => block(width: 100%, height: 9mm, fill: fill, inset: (x: 2mm), align(left + horizon, if value > 7 {
        text(size: 8.5pt, weight: 600, fill: ink-of, decimal(value, 1) + "%")
      })))
    ))
    v(-1.5mm)
  }
  v(2mm)
  legend(t)
}
#let draw-tenure(t) = {
  chart-title(t)
  let start = calc.floor(calc.min(..t.people.map(p => p.at(3)), t.end - 3))
  let first = calc.max(start, calc.floor(t.end) - 14)
  layout(area => {
    let (left-pad, wide, tall) = (62mm, area.width - 62mm, 7mm)
    let px(x) = left-pad + wide * (x - first) / (t.end - first)
    let years = range(first, calc.floor(t.end) + 1)
    let skip = calc.max(1, calc.ceil(years.len() / 9))
    box(width: 100%, height: t.people.len() * tall + 7mm, {
      for (i, year) in years.enumerate() {
        if calc.rem(i, skip) != 0 { continue }
        place(top + left, dx: px(year), line(angle: 90deg, length: t.people.len() * tall, stroke: 0.4pt + light))
        place(top + left, dx: px(year) - 5mm, dy: t.people.len() * tall + 1.5mm, box(width: 10mm, align(center, text(size: 6.8pt, fill: grey, str(year)))))
      }
      for (i, (fund, colour, name, since)) in t.people.enumerate() {
        place(top + left, dy: i * tall + 2mm, text(size: 8pt, name))
        place(top + left, dx: 38mm, dy: i * tall + 2.2mm, text(size: 6.8pt, fill: grey, fund))
        let from = calc.max(since, first)
        place(top + left, dx: px(from), dy: i * tall + 1.4mm, rect(width: px(t.end) - px(from), height: 4.2mm, fill: colours.at(colour)))
      }
    })
  })
}

// ---------- Text blocks ----------
#let draw-tiles(t) = grid(columns: (1fr,) * t.items.len(), gutter: 4mm, ..t.items.map(((name, value, note)) => block(
  width: 100%, height: 26mm, fill: ink, inset: 3mm, {
    text(size: 6.3pt, fill: soft, tracking: 0.35pt, upper(name))
    v(-1mm)
    text(font: "Inter Display", size: 15pt, weight: 600, fill: gold, value)
    v(-1.6mm)
    text(size: 7pt, fill: white, par(leading: 0.45em, note))
  },
)))
#let draw-findings(t) = block(width: 100%, fill: ink, inset: 5mm, breakable: false, {
  small-caps("Key findings", fill: gold)
  set text(fill: white, size: 8.8pt)
  for (name, body) in t.items { grid(columns: (4mm, 1fr), text(fill: gold)[•], [*#name.* #body]); v(-0.6mm) }
})
#let draw-references(t) = for (i, item) in t.items.enumerate() {
  let digest = item.at("sha256", default: "")
  let rows = ()
  if "file" in item { rows.push(("File", breakable-address(item.file))) }
  if item.at("url", default: "") != "" { rows.push(("Location", breakable-address(item.url))) }
  if "bytes" in item { rows.push(("File size", str(item.bytes) + " bytes")) }
  if digest != "" { rows.push(("SHA-256", text(size: 7pt, digest))) }
  block(width: 100%, fill: paper, stroke: (left: 2.5pt + gold), inset: 3.5mm, below: 3.5mm, breakable: false, {
    text(fill: bronze, weight: 600)[[#(i + 1)] #item.title]
    if item.at("detail", default: "") != "" { linebreak(); text(size: 8pt, item.detail) }
    if rows.len() > 0 {
      set text(size: 8pt)
      table(columns: (20mm, 1fr), stroke: none, inset: (x: 0mm, y: 0.8mm), ..rows.map(((k, v)) => (strong(k), v)).flatten())
    }
  })
}
#let of(x, y) = [#emph(x)#sub(y)]
#let formulas = (
  overlap: ("Portfolio overlap", [Σ min (#of("w", "1,i"), #of("w", "2,i"))]),
  growth: ("Annualised return", [(NAV#sub[end] ÷ NAV#sub[start])#super[1/years] − 1]),
  volatility: ("Standard deviation", [σ (monthly returns) × √12]),
  alpha: ("Jensen's alpha", [#of("R", "p") − [#of("R", "f") + β (#of("R", "m") − #of("R", "f"))]]),
  treynor: ("Treynor ratio", [(#of("R", "p") − #of("R", "f")) ÷ β]),
)
#let draw-formulas(t) = {
  block(below: 3mm)[
    #text(size: 9.5pt, weight: 600, t.title) \
    #text(size: 7.8pt, fill: grey)[#of("w", ""): weight of a security; #of("R", "p"): annualised fund return; #of("R", "m"): annualised benchmark return; #of("R", "f"): risk-free rate; β: beta]
  ]
  block(below: 6mm, table(
    columns: (32mm, 46mm, 1fr), stroke: none, inset: (x: 1.5mm, y: 1.55mm),
    fill: (_, y) => if y == 0 { ink } else if calc.even(y) { paper }, align: left + horizon,
    table.header(..("Measure", "Formula", "Computation").map(h => text(size: 8pt, fill: white, weight: 600, h))),
    ..t.rows.map(((name, body)) => (text(size: 7.8pt, weight: 600, formulas.at(name).at(0)), text(size: 7.8pt, formulas.at(name).at(1)), text(size: 7.8pt, body))).flatten()
  ))
}
#let draw-clauses() = {
  let clause(name, body) = block(below: 4mm, text(size: 8.6pt, fill: coal)[#text(fill: ink, weight: 600, name) \ #body])
  clause("Nature of the document")[This document has been generated from published data by Anveshi, an open-source software tool. It is neither investment research nor a recommendation, offer or solicitation to purchase, hold or redeem units of any fund. It does not take account of the objectives, financial situation or needs of any person. Prospective investors should consult the prospectus or offer document of each fund, and seek advice from an adviser authorised in their country where appropriate.]
  clause("Performance")[Past performance is not a reliable indicator of future results and may not be sustained. The value of investments may fall as well as rise, and investors may not recover the amount invested. Performance figures are net of fund expenses but do not reflect entry or exit charges, stamp duty or taxation. An index is unmanaged and cannot be invested in directly.]
  clause("Currency")[Returns are stated in the reporting currency of each fund. Where a fund is denominated in a currency other than that of the investor, changes in exchange rates may increase or decrease the return.]
  clause("Comparability")[The funds may be measured against different benchmark indices, have different inception dates, follow different disclosure rules and report at different dates. Relative statistics are to be interpreted accordingly.]
  clause("Accuracy and completeness")[The data have been obtained from sources considered reliable but have not been independently audited. No representation or warranty is given as to their accuracy, completeness or timeliness. In the event of any discrepancy, the documents published by the fund houses and the authorities prevail.]
  clause("Independence")[Anveshi is not affiliated with, endorsed by or acting on behalf of any fund house, authority, association or index provider. None of them has reviewed or approved this document.]
  clause("Intellectual property and use")[Fund data, index data and trade marks are the property of their respective owners. This document is intended for personal, non-commercial use. It must not be published, redistributed or sold.]
}

#let draw(t) = {
  if t.kind == "tiles" { draw-tiles(t) }
  else if t.kind == "order" { v(-1mm); text(size: 6.8pt, fill: grey)[Order of values: #t.text.]; v(1mm) }
  else if t.kind == "table" { draw-table(t) }
  else if t.kind == "measures" { draw-measures(t) }
  else if t.kind == "columns" { draw-columns(t) }
  else if t.kind == "bars" { draw-bars(t) }
  else if t.kind == "lines" { draw-lines(t) }
  else if t.kind == "scatter" { draw-scatter(t) }
  else if t.kind == "split" { draw-split(t) }
  else if t.kind == "tenure" { draw-tenure(t) }
  else if t.kind == "side" { grid(columns: (1fr, 1fr), gutter: 6mm, ..t.blocks.map(draw)) }
  else if t.kind == "source" {
    block(above: 3mm, below: 6.5mm, text(size: 6.8pt, fill: grey, par(leading: 0.5em)[#strong[Source:] #t.from #strong[Notes:] #t.notes]))
  }
  else if t.kind == "findings" { draw-findings(t) }
  else if t.kind == "text" { panel(t.title, t.text) }
  else if t.kind == "words" { panel(t.title, t.items.map(((word, meaning)) => [*#word*: #meaning]).join(" ")) }
  else if t.kind == "references" { draw-references(t) }
  else if t.kind == "formulas" { draw-formulas(t) }
  else if t.kind == "glossary" {
    chart-title((title: t.title, unit: "Terms used in this document"))
    grid(columns: (1fr, 1fr), column-gutter: 7mm, row-gutter: 2.8mm, ..t.items.map(((word, meaning)) => text(size: 8pt)[*#word.* #meaning]))
  }
  else if t.kind == "clauses" { draw-clauses() }
}

// ---------- Cover ----------
#let black-page(body) = page(paper: "a4", fill: ink, margin: 0mm, header: none, footer: none, { set text(fill: white); body })
#let logo(k) = box(width: 100 * k, height: 100 * k, {
  place(top + left, curve(
    stroke: (paint: white, thickness: 14.5 * k, cap: "round", join: "round"),
    curve.move((25.5 * k, 73.3 * k)), curve.line((50 * k, 26.3 * k)), curve.line((63.85 * k, 52.86 * k)),
  ))
  place(top + left, dx: 65.9 * k, dy: 63.35 * k, circle(radius: 8.6 * k, fill: gold))
})
#let signature(right-text) = {
  place(top + left, dx: 14mm, dy: 255mm, logo(0.2mm))
  place(top + left, dx: 35mm, dy: 263.4mm, big(17pt)[Anveshi])
  place(top + right, dx: -18mm, dy: 265mm, text(size: 10pt, fill: soft, right-text))
}
// Two discs of the same size. The part that both have is the overlap, to scale.
#let discs(middle) = {
  let radius = 52.0
  let share(gap) = (2 * radius * radius * calc.acos(gap / 2 / radius).rad() - gap / 2 * calc.sqrt(4 * radius * radius - gap * gap)) / (calc.pi * radius * radius)
  let (low, high) = (0.0, 2 * radius)
  for _ in range(40) {
    let gap = (low + high) / 2
    if share(gap) > d.overlap / 100 { low = gap } else { high = gap }
  }
  let scale = calc.min(1, 88 / (radius + low / 2))  // Two discs side by side must fit on the page.
  let r = radius * scale
  let (x1, x2) = (105 - low / 2 * scale, 105 + low / 2 * scale)
  for i in range(-1, 48) {
    for j in range(0, 26) {
      let (x, y) = (i * 4.6 + 1.5, middle - 57.5 + j * 4.6)
      let in1 = calc.pow(x - x1, 2) + calc.pow(y - middle, 2) < r * r
      let in2 = calc.pow(x - x2, 2) + calc.pow(y - middle, 2) < r * r
      let (colour, size) = if in1 and in2 { (gold, 1.9) } else if in1 { (white, 1.9) } else if in2 { (soft, 1.9) } else { (rgb("#282A30"), 0.5) }
      place(top + left, dx: (x - size) * 1mm, dy: (y - size) * 1mm, circle(radius: size * 1mm, fill: colour))
    }
  }
}
#black-page({
  place(top + left, dx: 18mm, dy: 30mm, box(width: 176mm, { set par(leading: 0.32em); big(44pt)[Comparative \ Fund Analysis] }))
  place(top + left, dx: 18mm, dy: 71mm, rect(width: 26mm, height: 1.2mm, fill: gold))
  place(top + left, dx: 18mm, dy: 80mm, box(width: 174mm, text(size: 15pt, weight: 300, par(leading: 0.6em)[#d.names.at(0) \ #d.names.at(1)])))
  discs(170)
  place(top + left, dx: 18mm, dy: 236mm, box(width: 174mm, text(size: 8.8pt, fill: soft)[Portfolio overlap of #decimal(d.overlap, 1)% by weight (gold) between #a (white) and #b (grey). Drawn to scale.]))
  signature(d.date)
})

// ---------- Pages ----------
#set page(
  paper: "a4",
  margin: (x: 17mm, top: 21mm, bottom: 18mm),
  header: {
    set text(size: 6.8pt, fill: grey)
    text(tracking: 0.45pt)[#upper(d.title) #h(2mm) | #h(2mm) #upper(d.date)]
    h(1fr)
    [Past performance is not a reliable indicator of future results.]
    v(-1.5mm)
    line(length: 100%, stroke: 0.8pt + gold)
  },
  footer: {
    set text(size: 6.8pt, fill: grey)
    [#d.code #h(5mm) For personal use. Not investment advice.]
    h(1fr)
    text(size: 7.5pt, fill: ink, weight: 600, context [#counter(page).get().first() / #counter(page).final().first()])
  },
)
#let front(title) = { big(21pt, title); v(1mm); line(length: 100%, stroke: 0.5pt + light) }

#front[Document Information]
#table(
  columns: (48mm, 1fr), stroke: none, inset: (x: 1.5mm, y: 1.7mm), fill: (_, y) => if calc.even(y) { paper },
  ..d.information.map(((k, v)) => (text(size: 8.4pt, weight: 600, k), text(size: 8.4pt, v))).flatten()
)
#v(3mm)
#draw((
  kind: "table", title: "Basis of preparation", unit: "Classification of data", head: ("Classification", "Description"),
  widths: ("30mm", "1fr"), right: (),
  rows: (
    ("Reported", "Disclosed by a fund house, an authority or an industry association and reproduced without adjustment."),
    ("Derived", "Computed from reported data in accordance with the methodology in the appendices."),
    ("n.d.", "Not disclosed in the sources. No estimate has been substituted."),
  ),
))
#text(size: 8.4pt, fill: coal)[
  Performance is stated net of fees and expenses, in the reporting currency of each fund. Returns for periods exceeding one year are annualised; returns for one year are absolute. Differences between returns are expressed in basis points (bps), where 100 bps equal one percentage point. Totals may not sum owing to rounding. Figures in square brackets refer to the section Data Sources and Verification.

  This document is to be read together with the section Important Information.
]
#pagebreak()

#front[Contents]
#context {
  let found = query(heading.where(level: 1))
  let place-of = 0
  for part in d.parts {
    v(3mm)
    small-caps(part.name)
    v(-0.5mm)
    for _ in part.sections {
      let h = found.at(place-of)
      grid(
        columns: (10mm, 1fr, auto), text(size: 10pt, weight: 600, fill: gold, two-digits(place-of + 1)), text(size: 10pt, h.body),
        text(size: 10pt, weight: 600, str(counter(page).at(h.location()).first())),
      )
      v(-0.4mm)
      place-of += 1
    }
  }
}

#set heading(numbering: n => two-digits(n))
#show heading.where(level: 1): it => block(below: 4mm, {
  text(font: "Inter Display", weight: 600, size: 30pt, fill: gold, context two-digits(counter(heading).get().first()))
  v(-4.5mm)
  big(21pt, it.body)
})
#for part in d.parts {
  for section in part.sections {
    pagebreak(weak: true)
    heading(level: 1, section.title)
    block(above: 4mm, text(weight: 300, size: 12pt, fill: coal, par(leading: 0.7em, section.finding)))
    line(length: 100%, stroke: 0.5pt + light)
    block(below: 7mm, text(size: 7.8pt, fill: bronze)[#strong[Objective.] #section.objective])
    for item in section.blocks { draw(item) }
  }
}

// ---------- Back cover ----------
#black-page(signature[github.com/pavankubair/anveshi])
