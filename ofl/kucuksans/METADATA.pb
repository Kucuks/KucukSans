name: "Kucuk Sans"
designer: "Abdulsamed Küçük, Rasmus Andersson"
license: "OFL"
category: "SANS_SERIF"
date_added: "2026-12-06"
fonts {
  name: "Kucuk Sans"
  style: "normal"
  weight: 400
  filename: "KucukSans[opsz,wght].ttf"
  post_script_name: "KucukSans-Regular"
  full_name: "Kucuk Sans Regular"
  copyright: "Copyright 2026 The Kucuk Sans Project Authors (https://github.com/Kucuks/KucukSans); Copyright 2026 Kucuks for the Kucuk Sans contributions; derived from Inter, Copyright (c) 2016 The Inter Project Authors (https://github.com/rsms/inter)"
}
fonts {
  name: "Kucuk Sans"
  style: "italic"
  weight: 400
  filename: "KucukSans-Italic[opsz,wght].ttf"
  post_script_name: "KucukSans-Italic"
  full_name: "Kucuk Sans Italic"
  copyright: "Copyright 2026 The Kucuk Sans Project Authors (https://github.com/Kucuks/KucukSans); Copyright 2026 Kucuks for the Kucuk Sans contributions; derived from Inter, Copyright (c) 2016 The Inter Project Authors (https://github.com/rsms/inter)"
}
subsets: "cyrillic"
subsets: "greek"
subsets: "greek-ext"
subsets: "latin"
subsets: "latin-ext"
subsets: "menu"
subsets: "vietnamese"
source {
  repository_url: "https://github.com/Kucuks/KucukSans"
  commit: "a386fd7ce22f88bc82c7609ce296446a43d2e8f9"
  branch: "main"
  files {
    source_file: "fonts/variable/KucukSans[opsz,wght].ttf"
    dest_file: "KucukSans[opsz,wght].ttf"
  }
  files {
    source_file: "fonts/variable/KucukSans-Italic[opsz,wght].ttf"
    dest_file: "KucukSans-Italic[opsz,wght].ttf"
  }
  files {
    source_file: "OFL.txt"
    dest_file: "OFL.txt"
  }
  files {
    source_file: "documentation/ARTICLE.en_us.html"
    dest_file: "article/ARTICLE.en_us.html"
  }
  files {
    source_file: "documentation/kucuk-sans-specimen.png"
    dest_file: "article/kucuk-sans-specimen.png"
  }
}
axes {
  tag: "opsz"
  min_value: 14.0
  max_value: 32.0
}
axes {
  tag: "wght"
  min_value: 100.0
  max_value: 900.0
}
