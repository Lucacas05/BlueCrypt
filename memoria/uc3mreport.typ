// "THE BEER-WARE LICENSE" (Revision 42):
// L. Daniel Casais <@rajayonin> wrote this file. As long as you retain this
// notice you can do whatever you want with this stuff. If we meet some day, and
// you think this stuff is worth it, you can buy me a beer in return.
//
// Adaptado para BlueCrypt: Times New Roman 11 pt con interlineado simple, como
// pide el enunciado, y portada con los datos del entregable.

#let azuluc3m = rgb("#000e78")

#let cover(
  degree,
  subject,
  project,
  title,
  subtitle,
  year,
  logo,
  group: none,
  practice-id: none,
  authors: (),
  repo: none,
  professor: none,
  language: "es",
) = [
  #set align(center)
  #set text(azuluc3m)
  #set text(size: 17pt)
  #set page(header: [], footer: [])

  #image(logo, width: 45%)
  #v(1em)

  #emph(degree)

  #subject #year.at(0)/#year.at(1)\
  Grupo #group

  #v(2em)

  #emph(project)\
  #text(25pt)["#title"]
  #if subtitle != none [
    \ #text(15pt, subtitle)
  ]

  #line(length: 70%, stroke: azuluc3m)

  // autores
  #{
    set text(20pt)
    for author in authors [
      #author.name #author.surname \
      #text(15pt, author.email)\
    ]
  }

  #v(1.5em)

  #{
    set text(13pt)
    if practice-id != none [
      *ID de grupo de prácticas:* #practice-id \
    ]
    if repo != none [
      #link(repo)
    ]
  }

  #if professor != none [
    #v(2em)
    *Profesor*\
    #professor
  ]

  #pagebreak()
  #counter(page).update(1)
]


// Autores en formato corto para el pie de página
#let shortauthors(authors: ()) = {
  for (i, author) in authors.enumerate() {
    for name in author.name.split(" ") {
      name.at(0) + ". "
    }
    author.surname.split(" ").at(0)
    if i < authors.len() - 2 {
      ", "
    } else if i == authors.len() - 2 {
      " & "
    }
  }
}


#let conf(
  degree: "",
  subject: "",
  year: (),
  authors: (),
  project: "",
  title: "",
  subtitle: none,
  group: none,
  practice-id: none,
  repo: none,
  professor: none,
  language: "es",
  toc: true,
  logo: "",
  doc,
) = {

  /* TEXT */

  set text(font: "Times New Roman", size: 11pt, lang: language)
  set par(leading: 0.65em, spacing: 1em, justify: true)


  /* HEADINGS */

  set heading(numbering: "1.")
  show heading: set text(azuluc3m)
  show heading: set block(above: 1.4em, below: 1em)
  show selector(<nonumber>): set heading(numbering: none)


  /* FIGURES */

  show figure.caption: it => {
    [
      #set text(azuluc3m, weight: "semibold")
      #it.supplement #context it.counter.display(it.numbering):
    ]
    it.body
  }

  show figure: it => {
    let figure_spacing = 0.75em
    if it.placement == none {
      block(it, inset: (y: figure_spacing))
    } else if it.placement == top {
      place(it.placement, float: true,
        block(width: 100%, inset: (bottom: figure_spacing), align(center, it)))
    } else if it.placement == bottom {
      place(it.placement, float: true,
        block(width: 100%, inset: (top: figure_spacing), align(center, it)))
    }
  }

  show figure.where(kind: table): set figure.caption(position: top)


  /* REFERENCES & LINKS */

  show ref: set text(azuluc3m)
  show link: set text(azuluc3m)


  /* PAGE LAYOUT */

  set page(
    paper: "a4",
    margin: (y: 2.5cm, x: 3cm),

    header: [
      #set text(azuluc3m)
      #project
      #h(1fr)
      #subject, grp. #group

      #v(-0.7em)
      #line(length: 100%, stroke: 0.4pt + azuluc3m)
    ],

    footer: context [
      #line(length: 100%, stroke: 0.4pt + azuluc3m)
      #v(-0.4em)

      #set align(right)
      #set text(azuluc3m)
      #shortauthors(authors: authors)
      #h(1fr)
      #counter(page).display("pg. 1 de 1", both: true)
    ],
  )


  /* COVER */

  cover(
    degree,
    subject,
    project,
    title,
    subtitle,
    year,
    logo,
    group: group,
    practice-id: practice-id,
    authors: authors,
    repo: repo,
    professor: professor,
    language: language,
  )


  /* TOC */

  if toc {
    outline(title: "Tabla de Contenidos")
    pagebreak()
  }

  doc
}
