from __future__ import annotations

from comfyui_support_tools.shared.contracts.body_prompt_settings import BodyPromptSettings


# {
#   責務: [parse_float: 入力文字列を小数へ変換する]
#   処理: [1: 前後の空白を除く, 2: 全角カンマと半角カンマを小数点へ置換する, 3: 空なら None, 4: float へ変換する]
#   引数: [text: 入力文字列]
#   戻り値: [float | None: 変換した値、空文字なら None]
#   補足: [変換できない文字列は ValueError を送出する]
# }
def parse_float(text: str):
    text = text.strip().replace("，", ",").replace(",", ".")
    if text == "":
        return None
    return float(text)


# {
#   責務: [parse_int: 入力文字列を整数へ変換する]
#   処理: [1: 前後の空白を除く, 2: 空なら None, 3: float経由で int へ変換する]
#   引数: [text: 入力文字列]
#   戻り値: [int | None: 変換した値、空文字なら None]
#   補足: [変換できない文字列は ValueError を送出する]
# }
def parse_int(text: str):
    text = text.strip()
    if text == "":
        return None
    return int(float(text))


# {
#   責務: [parse_body_input: 身体プロンプト設定の文字列を計算用の値dictへ変換する]
#   処理: [1: 身長・体重・各寸法を小数へ変換する, 2: 年齢を整数へ変換する, 3: カップを大文字にする, 4: 空値は None にする]
#   引数: [settings: 身体プロンプト設定]
#   戻り値: [dict: 計算用の値dict]
# }
def parse_body_input(settings: BodyPromptSettings) -> dict:
    return {
        "height": parse_float(settings.height),
        "weight": parse_float(settings.weight),
        "bust": parse_float(settings.bust),
        "waist": parse_float(settings.waist),
        "hips": parse_float(settings.hips),
        "cup": settings.cup.strip().upper() or None,
        "age": parse_int(settings.age),
    }


# {
#   責務: [estimate_underbust: ウエストと年齢からアンダーを推定する]
#   処理: [1: ウエストか年齢が無ければ None, 2: 年齢ごとの加算値をウエストへ足す]
#   引数: [data: 計算用の値dict]
#   戻り値: [float | None: 推定したアンダー、推定できなければ None]
# }
def estimate_underbust(data: dict):
    if data["waist"] is None:
        return None
    age = data["age"]
    if age is None:
        return None
    if age < 8:
        return data["waist"] + 2
    elif data["age"] < 10:
        return data["waist"] + 3
    elif data["age"] < 12:
        return data["waist"] + 4
    elif data["age"] < 13:
        return data["waist"] + 5
    elif data["age"] < 14:
        return data["waist"] + 6
    elif data["age"] < 15:
        return data["waist"] + 7
    elif data["age"] < 16:
        return data["waist"] + 8
    elif data["age"] < 18:
        return data["waist"] + 9
    else:
        return data["waist"] + 11


# {
#   責務: [estimate_cup: 入力カップがあればそれを、無ければバストとアンダーの差からカップを推定する]
#   処理: [1: 入力カップがあれば返す, 2: バストかアンダーが無ければ None, 3: 差を段階表と比べてカップ記号を返す]
#   引数: [data: 計算用の値dict, under: 推定アンダー]
#   戻り値: [str | None: カップ記号、判定できなければ None]
# }
def estimate_cup(data: dict, under):
    if data["cup"]:
        return data["cup"]
    if data["bust"] is None or under is None:
        return None
    diff = data["bust"] - under
    if diff < 5:
        return "AA"
    if diff < 10:
        return "A"
    if diff < 12.5:
        return "B"
    if diff < 15:
        return "C"
    if diff < 17.5:
        return "D"
    if diff < 20:
        return "E"
    if diff < 22.5:
        return "F"
    if diff < 25:
        return "G"
    if diff < 27.5:
        return "H"
    if diff < 30:
        return "I"
    if diff < 32.5:
        return "J"
    if diff < 35:
        return "K"
    if diff < 37.5:
        return "L"
    if diff < 40:
        return "M"
    if diff < 42.5:
        return "N"
    if diff < 45:
        return "O"
    if diff < 47.5:
        return "P"
    if diff < 50:
        return "Q"
    if diff < 52.5:
        return "R"
    if diff < 55:
        return "S"
    if diff < 57.5:
        return "T"
    if diff < 60:
        return "U"
    if diff < 62.5:
        return "V"
    if diff < 65:
        return "W"
    if diff < 67.5:
        return "X"
    if diff < 70:
        return "Y"
    if diff < 72.5:
        return "Z"
    return "ZZ"


# {
#   責務: [calculate_bmi: 身長と体重からBMIを計算する]
#   処理: [1: 身長と体重が両方あれば体重を身長(m)の二乗で割る, 2: 足りなければ None]
#   引数: [data: 計算用の値dict]
#   戻り値: [float | None: BMI、計算できなければ None]
# }
def calculate_bmi(data: dict):
    if data["height"] and data["weight"]:
        return data["weight"] / ((data["height"] / 100) ** 2)
    return None


# {
#   責務: [generate_body_tags: 年齢・身体値・BMI・カップからタグlistを作る]
#   処理: [1: 年齢区分のタグを足す, 2: 身長・BMI・ウエスト・ヒップの区分を足す, 3: カップ別のタグを足す, 4: 共通タグを足す]
#   引数: [data: 計算用の値dict, bmi: BMI, cup: カップ記号]
#   戻り値: [list[str]: 付与するタグlist]
# }
def generate_body_tags(data: dict, bmi, cup):
    tags = []
    age = data["age"]

    if age:
        if age < 7:
            tags += ["toddler"]
        elif age < 12:
            tags += ["child"]
        elif age < 15:
            tags += ["pre-teen"]
        elif age < 18:
            tags += ["teenager"]
        elif age < 25:
            tags += ["young girl"]

        if age < 6:
            tags += ["preschooler girl"]
        elif 6 < age <= 12:
            tags += ["js", "elementary School student girl"]
        elif 12 < age <= 15:
            tags += ["jc", "junior high school student girl"]
        elif 15 < age <= 18:
            tags += ["jk", "high school student girl"]
        elif 18 < age <= 22:
            tags += ["college student girl", "university student girl", "jd"]

    if data["height"]:
        if data["height"] < 150:
            tags += ["petite", "short height"]
        elif data["height"] > 165:
            tags += ["tall"]

    if bmi:
        if bmi < 17:
            tags += ["slim body", "delicate frame"]
        elif bmi < 20:
            tags += ["slim body"]
        else:
            tags += ["average body"]

    if cup == "AA":
        tags += ["flat chest"]
    elif cup == "A":
        tags += ["flat chest", "very small breasts"]
    elif cup == "B":
        tags += ["small breasts"]
    elif cup == "C":
        tags += ["medium breasts", "small breasts"]
    elif cup == "D":
        tags += ["medium breasts"]
    elif cup == "E":
        tags += ["large breasts", "medium breasts"]
    elif cup == "F":
        tags += ["large breasts"]
    elif cup == "G":
        tags += ["large breasts", "busty"]
    elif cup == "H":
        tags += ["huge breasts", "large breasts", "busty"]
    elif cup in ["I", "J", "K"]:
        tags += ["huge breasts", "busty"]
    else:
        tags += ["gigantic breasts"]

    if data["waist"]:
        if data["waist"] < 63:
            tags += ["slim waist"]

    if data["hips"]:
        if data["hips"] < 80:
            tags += ["small hips"]
        elif data["hips"] < 90:
            tags += ["balanced hips"]
        else:
            tags += ["wide hips"]

    tags += ["feminine proportions", "compact build"]
    return tags


# {
#   責務: [generate_prompt: 計算済みの値とタグから生成プロンプト文字列を組み立てる]
#   処理: [1: 基本タグと年齢タグを並べる, 2: 各タグを括弧で囲む, 3: 年齢・身長・体重・寸法の説明を足す, 4: カンマ区切りで連結する]
#   引数: [data: 計算用の値dict, cup: カップ記号, tags: 付与するタグlist]
#   戻り値: [str: 生成プロンプト]
# }
def generate_prompt(data: dict, cup, tags: list[str]) -> str:
    prompt = ["1girl"]
    age = data["age"]

    if age:
        prompt.append(f"({age} years old girl)")

    for tag in tags:
        prompt.append(f"({tag})")

    if age:
        prompt.append(f"(The girl's age is {int(age)} years old)")
    if data["height"]:
        prompt.append(f"(The girl's height is {int(data['height'])}cm)")
    if data["weight"]:
        prompt.append(f"(The girl's weight is {int(data['weight'])}kg)")

    if data["bust"]:
        prompt.append(f"(the girl's Bust size is {int(data['bust'])}cm)")
    if cup:
        prompt.append(f"({cup} cup breasts)")

    if data["waist"]:
        prompt.append(f"(the girl's Waist size is {int(data['waist'])}cm)")
    if data["hips"]:
        prompt.append(f"(the girl's Hips size is {int(data['hips'])}cm)")

    return ", ".join(prompt)


# {
#   責務: [build_body_prompt: 身体プロンプト設定から生成プロンプト文字列を作る]
#   処理: [1: 入力を値dictへ変換する, 2: アンダー・カップ・BMIを推定する, 3: タグを作り、プロンプトを組み立てる]
#   引数: [settings: 身体プロンプト設定の値]
#   戻り値: [str: 生成プロンプト]
#   補足: [ファイル入出力やGUI操作を持たないため、テストや他の入口からも使える]
# }
def build_body_prompt(settings: BodyPromptSettings) -> str:
    data = parse_body_input(settings)
    under = estimate_underbust(data)
    cup = estimate_cup(data, under)
    bmi = calculate_bmi(data)
    tags = generate_body_tags(data, bmi, cup)
    return generate_prompt(data, cup, tags)
