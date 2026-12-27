# MMD Character Creator リグ・モーフ・物理仕様（純粋ロジック）

[English](../en/mmd_character/README.md)

## 要約

MMD Character Creator（Issue #375）の第1段階として、PMX生成の前提となる **リグ（ボーン）・モーフ・物理（剛体・ジョイント）の仕様データ** と、その **検証ロジック** だけを提供します。モデル生成・PMX書き出し・GUI・外部バックエンドは扱いません。すべて入力データだけで決まる純粋関数・不変データで、実モデルやPMXは使いません。

## 対象と範囲

| 項目 | 第1段階の扱い |
| --- | --- |
| `MmdRigSpec`（リグ・モーフ・物理の不変データ） | 実装済み（`shared/mmd_rig_spec.py`） |
| MMD標準ボーン表（親子関係の簡略版） | 実装済み（`standard_bone_specs`） |
| 必須モーフ表（まばたき・基本表情・あいうえお） | 実装済み（`required_morph_specs`） |
| ボーン階層の検証（重複・親の存在・単一ルート・循環・必須ボーン） | 実装済み（`shared/mmd_rig_validation.py`） |
| モーフのパネル・必須モーフの検証 | 実装済み |
| IK（足IK）の参照・反復設定の検証 | 実装済み |
| 剛体・ジョイントの参照・範囲・ばね係数の検証 | 実装済み |
| 誤りの全件収集と例外化（`collect_rig_spec_errors` / `validate_rig_spec`） | 実装済み |
| skinning weight・頂点データの生成 | 範囲外（後続段階） |
| 3D生成・mesh cleanup・autorig（SkinTokens / UniRig 等）のadapter | 範囲外（後続段階） |
| VRM / VRoid 経路・Free3D 経路の切替 | 範囲外（後続段階） |
| 表情の頂点モーフ生成・あいうえおの形状作成 | 範囲外（後続段階） |
| 剛体・ジョイントの自動推定（hair / skirt 等） | 範囲外（後続段階） |
| PMX 書き出し・PMX読込・PMX validation の実行 | 範囲外（後続段階） |
| preview（T-pose・歩行・物理シミュレーション） | 範囲外（後続段階） |
| GUI（Basic / Advanced / Review） | 範囲外（後続段階） |
| 実モデル・実PMXでの確認 | 未確認（本段階はGPU・モデル推論を使わない） |

## データモデル

- `BoneSpec(name, parent)`: ボーン1本。ルート（`全ての親`）だけ `parent` が `None`。
- `MorphSpec(name, panel)`: 頂点モーフ1つ。`panel` は MMD のパネル番号（1: 眉、2: 目、3: 口、4: その他）。
- `IkChainSpec(name, effector_bone, chain_length, loop_count)`: IKチェーン1本。
- `RigidBodySpec(...)`: 剛体1つ。追従ボーン、衝突グループ（0〜15）、非衝突マスク（0〜0xFFFF）、形状（sphere / box / capsule）、寸法、質量、減衰・反発・摩擦（0〜1）、モード（0 / 1 / 2）。
- `JointSpec(...)`: 剛体同士のジョイント。移動・回転の上下限と、移動・回転のばね係数（各3要素）。
- `MmdRigSpec(bones, morphs, ik_chains, rigid_bodies, joints)`: 上記をまとめた不変データ。一覧は構築時に tuple へ変換する。

## 検証ルール

- ボーン: 名前は空でなく一意。ルートは `全ての親` の1つだけ。親は存在すること。親を辿って循環なくルートへ届くこと。MMD標準ボーン表の全名前が含まれること。
- モーフ: 名前は空でなく一意。パネルは 1〜4。必須モーフ（まばたき・笑い・怒り・悲しい・驚き・あいうえお）が含まれること。
- IK: 名前は一意。必須IK（`左足ＩＫ`・`右足ＩＫ`）が含まれること。末端ボーンは存在すること。チェーン長と反復回数は1以上の整数。
- 剛体: 追従ボーンは存在すること。衝突グループ・マスク・形状・モードは許容範囲内。寸法は3要素の正の実数。質量は0以上、減衰・反発・摩擦は0〜1。
- ジョイント: 接続先の両剛体が存在すること。上限・下限は3要素で、各軸で下限が上限以下。ばね係数は3要素で0以上。
- 数値は有限な実数のみ（boolとNaN・無限大は不正）。
- 誤りは全件まとめて返す。`validate_rig_spec` は誤りが1件でもあれば、全誤りを改行で連結した `ValueError` を送出する。

## 決定性と副作用

- 入力だけで結果が決まり、乱数・時刻・ファイルI/Oを使わない。import時の副作用はない。
- 仕様データは不変（frozen dataclass）。検証は入力を変更しない。

## 座標・パス

- 本段階はファイルパスを扱わない。後続段階でファイルを扱う場合は `PurePosixPath` による論理パスを使う。

## テスト

- `tests/test_mmd_rig_spec.py`: 標準データの性質、正常系、ボーン・モーフ・IK・剛体・ジョイントの各誤り、誤りの全件収集、不変性。

## 後続段階

1. モデル生成アダプタ（3D生成・autorig）からのボーン・weight入力の受け口。
2. MMD bone mapper と skinning weight の検証（本段階の仕様を入力にする）。
3. morph 生成（あいうえお・表情）と物理の自動設定。
4. PMX 書き出しと PMX validation、preview、GUI。
