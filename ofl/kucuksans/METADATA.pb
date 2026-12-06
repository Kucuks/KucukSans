name: "Kucuk Sans"
designer: "Samed Kucuk, Rasmus Andersson"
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
  copyright: "Copyright 2026 The Kucuk Sans Project Authors (https://github.com/Kucuks/KucukSans); derived from Inter, Copyright 2016 The Inter Project Authors"
}
fonts {
  name: "Kucuk Sans"
  style: "italic"
  weight: 400
  filename: "KucukSans-Italic[opsz,wght].ttf"
  post_script_name: "KucukSans-Italic"
  full_name: "Kucuk Sans Italic"
  copyright: "Copyright 2026 The Kucuk Sans Project Authors (https://github.com/Kucuks/KucukSans); derived from Inter, Copyright 2016 The Inter Project Authors"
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
  commit: "97d1ae04b4fe06198b6b39db9d178ec6856747ec"
  config_yaml: "sources/config.yaml"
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
