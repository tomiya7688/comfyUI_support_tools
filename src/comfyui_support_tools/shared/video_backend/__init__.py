"""動画処理バックエンド（Built-in libav / Bundled FFmpeg CLI / External FFmpeg CLI）の方式選択と解決。

第1段階では、候補の列挙・優先順位・利用可否の判定結果の型と解決の純粋ロジックだけを置く。
ファイル探索、外部プロセス起動、libav の読み込みは行わない。
"""
