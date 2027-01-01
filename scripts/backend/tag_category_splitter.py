from __future__ import annotations

from pathlib import Path


# {
# 責務: [ TagCategorySplitter: タグ行を用途別カテゴリと複合カテゴリへ分けて書き出す ]
# フィールド: [ CATEGORIES: 出力カテゴリの順序, _KEYWORDS: カテゴリごとの判定キーワード ]
# 処理: [ 1: タグ行を分割する, 2: 各タグを用途カテゴリへ振り分ける, 3: 複合カテゴリを組み立てる, 4: カテゴリ別ファイルへ書き出す ]
# }
class TagCategorySplitter:
    """タグ行を用途別カテゴリと複合カテゴリへ分けて書き出す。"""

    CATEGORIES = (
        "character", "pose", "clothes", "image_style", "background", "situation", "expression",
        "character_clothes", "pose_situation", "pose_situation_expression",
        "pose_situation_background_expression", "background_image_style",
    )
    _KEYWORDS = {
        "clothes": ("shirt", "t-shirt", "dress", "skirt", "pants", "shorts", "bra", "panties", "underwear", "jacket", "coat", "uniform", "sweater", "hoodie", "blouse", "sleeves", "socks", "shoes", "boots", "hat", "necklace", "ribbon", "bikini", "swimsuit", "clothes", "clothing", "衣", "服", "スカート", "シャツ"),
        "expression": ("smile", "laugh", "cry", "angry", "sad", "surprised", "blush", "embarrassed", "expression", "grin", "open mouth", "closed eyes", "winking", "wink", "涙", "笑"),
        "pose": ("standing", "sitting", "lying", "kneeling", "walking", "running", "jumping", "leaning", "arms", "hand", "leg", "feet", "pose", "from ", "looking at", "cowboy shot", "upper body", "full body", "profile", "背中", "座り", "立ち"),
        "background": ("background", "indoors", "outdoors", "room", "bedroom", "classroom", "street", "city", "forest", "beach", "sky", "sea", "mountain", "wall", "window", "floor", "furniture", "scenery", "landscape", "背景", "室内", "屋外"),
        "situation": ("night", "day", "sunset", "rain", "snow", "festival", "school", "bath", "pool", "bed", "office", "restaurant", "party", "date", "lighting", "weather", "夜", "雨", "雪"),
        "image_style": ("masterpiece", "best quality", "high quality", "quality", "detailed", "anime", "illustration", "realistic", "photorealistic", "style", "artist", "render", "watercolor", "sketch", "lineart", "8k", "4k", "美麗", "高品質"),
    }

    # {
    # 責務: [ split_tags: カンマ区切りのタグ行を空でないタグ一覧にする ]
    # 処理: [ 1: カンマで分割する, 2: 前後空白を除く, 3: 空でないタグを返す ]
    # 引数: [ line: タグ行 ]
    # 戻り値: [ tags: タグの一覧 ]
    # }
    @staticmethod
    def split_tags(line: str) -> list[str]:
        return [tag.strip() for tag in line.split(",") if tag.strip()]

    # {
    # 責務: [ classify: タグ一覧を用途別カテゴリと複合カテゴリへ振り分ける ]
    # 処理: [ 1: 基本カテゴリの器を作る, 2: 各タグのカテゴリを判定して追加する, 3: 基本カテゴリを組み合わせて複合カテゴリを作る, 4: 全カテゴリの辞書を返す ]
    # 引数: [ tags: タグ一覧 ]
    # 戻り値: [ groups: カテゴリ名からタグ一覧への辞書 ]
    # }
    def classify(self, tags: list[str]) -> dict[str, list[str]]:
        groups = {category: [] for category in self.CATEGORIES[:7]}
        for tag in tags:
            category = self._category_for(tag)
            groups[category].append(tag)
        groups["character_clothes"] = [*groups["character"], *groups["clothes"]]
        groups["pose_situation"] = [*groups["pose"], *groups["situation"]]
        groups["pose_situation_expression"] = [*groups["pose_situation"], *groups["expression"]]
        groups["pose_situation_background_expression"] = [*groups["pose_situation_expression"], *groups["background"]]
        groups["background_image_style"] = [*groups["background"], *groups["image_style"]]
        return groups

    # {
    # 責務: [ _category_for: 1つのタグの用途カテゴリを判定する ]
    # 処理: [ 1: 小文字化と_の空白置換をする, 2: 判定順にキーワードを含むか調べる, 3: 一致したカテゴリを返す, 4: 一致しなければcharacterを返す ]
    # 引数: [ tag: 判定するタグ ]
    # 戻り値: [ category: 用途カテゴリ名 ]
    # }
    def _category_for(self, tag: str) -> str:
        normalized = tag.casefold().replace("_", " ")
        for category in ("clothes", "expression", "pose", "background", "situation", "image_style"):
            if any(keyword in normalized for keyword in self._KEYWORDS[category]):
                return category
        return "character"

    # {
    # 責務: [ process_file: 1つのタグファイルを分類し、カテゴリ別ファイルへ書き出す ]
    # 処理: [ 1: 入力ファイルの相対位置を求める, 2: 各行を分類して行を集める, 3: カテゴリごとに出力先を作って書き込む, 4: 出力先の辞書を返す ]
    # 引数: [ source: 入力ファイル, input_root: 入力の基準フォルダ, output_root: 出力の基準フォルダ ]
    # 戻り値: [ outputs: カテゴリ名から出力パスへの辞書 ]
    # 副作用: [ ファイル: カテゴリごとのtxtを作成または上書きする ]
    # }
    def process_file(self, source: Path, input_root: Path, output_root: Path) -> dict[str, Path]:
        relative = source.relative_to(input_root)
        category_lines = {category: [] for category in self.CATEGORIES}
        for line in source.read_text(encoding="utf-8").splitlines():
            groups = self.classify(self.split_tags(line))
            for category, tags in groups.items():
                category_lines[category].append(", ".join(tags))
        outputs = {}
        for category, lines in category_lines.items():
            target = output_root / category / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
            outputs[category] = target
        return outputs

    # {
    # 責務: [ write_category_lines: 分類済みのカテゴリ行をカテゴリ別txtへ書き出す ]
    # 処理: [ 1: カテゴリごとの出力パスを作る, 2: 行が無ければ空の内容にする, 3: 書き込んで出力先を記録する, 4: 出力先の辞書を返す ]
    # 引数: [ category_lines: カテゴリ名から行一覧への辞書, output_root: 出力フォルダ ]
    # 戻り値: [ outputs: カテゴリ名から出力パスへの辞書 ]
    # 副作用: [ ファイル: カテゴリごとのtxtを作成または上書きする ]
    # }
    def write_category_lines(self, category_lines: dict[str, list[str]], output_root: Path) -> dict[str, Path]:
        outputs = {}
        for category in self.CATEGORIES:
            target = output_root / f"{category}.txt"
            lines = category_lines.get(category, [])
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
            outputs[category] = target
        return outputs
