import copy
from pathlib import Path

from ..context import *
from .generation_backend_catalog import WorkflowModelInput

# {
# 責務: [ ComfyUIClient: ComfyUIへのHTTP接続と画像生成ワークフローの送受信を担う ]
# フィールド: [ DEFAULT_WORKFLOW_PATH: 既定のAPI形式フローのパス, SAMPLER_MAP: 表示名からComfyUIのsampler名への対応表, base_url: ComfyUIのベースURL, timeout: 生成完了待ちのタイムアウト ]
# 処理: [ 1: ワークフローを読み込むか既定から組み立てる, 2: 生成パラメータを反映する, 3: 送信して完了を待ち画像を取得する ]
# }
class ComfyUIClient:
    DEFAULT_WORKFLOW_PATH = resolve_comfy_flow_path("default.json")
    SAMPLER_MAP = {
        "Euler": "euler",
        "Euler a": "euler_ancestral",
        "DPM++ 2M": "dpmpp_2m",
        "DPM++ 2M Karras": "dpmpp_2m",
        "DPM++ SDE": "dpmpp_sde",
        "DPM++ SDE Karras": "dpmpp_sde",
    }

    # {
    # 責務: [ __init__: ComfyUIクライアントの接続先とタイムアウトを設定する ]
    # 処理: [ 1: requestsが無ければ例外にする, 2: base_urlの末尾スラッシュを除去して保存する, 3: timeoutを保存する ]
    # 引数: [ base_url: ComfyUIのベースURL, timeout: 生成完了待ちの秒数 ]
    # 戻り値: []
    # エラー: [ RuntimeError: requestsが利用できない場合 ]
    # }
    def __init__(self, base_url="http://127.0.0.1:8188", timeout=10000):
        if requests is None:
            raise RuntimeError("requests がインストールされていません")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    # {
    # 責務: [ interrupt: ComfyUIに実行中の生成の中断を要求する ]
    # 処理: [ 1: interruptエンドポイントへPOSTする, 2: HTTPエラーを例外として上げる ]
    # 引数: []
    # 戻り値: []
    # 副作用: [ ComfyUI: 実行中のジョブを中断する ]
    # }
    def interrupt(self):
        response = requests.post(f"{self.base_url}/interrupt", timeout=10)
        response.raise_for_status()

    # {
    # 責務: [ sampler_name: 表示名のsamplerをComfyUIのsampler名へ変換する ]
    # 処理: [ 1: SAMPLER_MAPに一致すればその値を返す, 2: なければ小文字化し空白をアンダースコアに置換する ]
    # 引数: [ value: sampler表示名 ]
    # 戻り値: [ name: ComfyUIのsampler名 ]
    # }
    @classmethod
    def sampler_name(cls, value):
        return cls.SAMPLER_MAP.get(value, value.strip().lower().replace(" ", "_"))

    # {
    # 責務: [ scheduler_name: sampler表示名からschedulerを決める ]
    # 処理: [ 1: 表示名にKarrasを含むか確認する, 2: 含めばkarras、それ以外はnormalを返す ]
    # 引数: [ value: sampler表示名 ]
    # 戻り値: [ name: scheduler名 ]
    # }
    @staticmethod
    def scheduler_name(value):
        return "karras" if "Karras" in value else "normal"

    # {
    # 責務: [ _queue_and_fetch: ワークフローをキューへ送り、完了した最初の出力画像を取得する ]
    # 処理: [ 1: /promptへ送信しprompt_idを得る, 2: 履歴をポーリングして完了を待つ, 3: 停止要求があればNoneを返す, 4: エラー状態なら例外を上げる, 5: 最初の出力画像をダウンロードして返す, 6: タイムアウトなら例外を上げる ]
    # 引数: [ workflow: API形式のワークフロー, stop_event: 停止要求を表すEvent（省略可） ]
    # 戻り値: [ image: 画像のバイト列（停止時はNone） ]
    # エラー: [ RuntimeError: prompt_idがない・生成エラー・出力画像がない, TimeoutError: 制限時間内に完了しない ]
    # 副作用: [ 通信: ComfyUIへ生成要求と画像取得を行う ]
    # }
    def _queue_and_fetch(self, workflow, stop_event=None):
        response = requests.post(
            f"{self.base_url}/prompt",
            json={"prompt": workflow},
            timeout=min(self.timeout, 60),
        )
        response.raise_for_status()
        prompt_id = response.json().get("prompt_id")
        if not prompt_id:
            raise RuntimeError(f"ComfyUIからprompt_idが返りません: {response.text[:200]}")

        deadline = time.time() + self.timeout
        while time.time() < deadline:
            if stop_event is not None and stop_event.is_set():
                return None
            history_response = requests.get(
                f"{self.base_url}/history/{prompt_id}",
                timeout=30,
            )
            history_response.raise_for_status()
            history = history_response.json().get(prompt_id)
            if history:
                status = history.get("status", {})
                if status.get("status_str") == "error":
                    messages = status.get("messages", [])
                    raise RuntimeError(f"ComfyUI生成エラー: {messages}")
                for output in history.get("outputs", {}).values():
                    for image_info in output.get("images", []):
                        image_response = requests.get(
                            f"{self.base_url}/view",
                            params={
                                "filename": image_info["filename"],
                                "subfolder": image_info.get("subfolder", ""),
                                "type": image_info.get("type", "output"),
                            },
                            timeout=60,
                        )
                        image_response.raise_for_status()
                        return image_response.content
                raise RuntimeError("ComfyUIの履歴に出力画像がありません")
            time.sleep(0.5)
        raise TimeoutError(f"ComfyUI生成が{self.timeout}秒以内に完了しませんでした")

    # {
    # 責務: [ _workflow: 既定のtxt2imgワークフローを組み立てる ]
    # 処理: [ 1: KSampler・モデル・プロンプト・VAE・保存ノードを定義する, 2: sampler名とschedulerを変換して設定する, 3: latent_nodeが無ければ空latentを追加する, 4: ワークフロー辞書を返す ]
    # 引数: [ prompt: 正プロンプト, negative: 負プロンプト, checkpoint: モデル名, steps: 生成ステップ数, cfg: CFG値, sampler: sampler表示名, width: 画像幅, height: 画像高さ, denoise: ノイズ除去強度, latent_node: 入力latentの接続先（省略可） ]
    # 戻り値: [ workflow: API形式のワークフロー辞書 ]
    # }
    def _workflow(
        self,
        prompt,
        negative,
        checkpoint,
        steps,
        cfg,
        sampler,
        width,
        height,
        denoise=1.0,
        latent_node=None,
    ):
        workflow = {
            "3": {
                "class_type": "KSampler",
                "inputs": {
                    "cfg": cfg,
                    "denoise": denoise,
                    "latent_image": ["5", 0] if latent_node is None else latent_node,
                    "model": ["4", 0],
                    "negative": ["7", 0],
                    "positive": ["6", 0],
                    "sampler_name": self.sampler_name(sampler),
                    "scheduler": self.scheduler_name(sampler),
                    "seed": secrets.randbelow(2**63),
                    "steps": steps,
                },
            },
            "4": {
                "class_type": "CheckpointLoaderSimple",
                "inputs": {"ckpt_name": checkpoint},
            },
            "6": {
                "class_type": "CLIPTextEncode",
                "inputs": {"clip": ["4", 1], "text": prompt},
            },
            "7": {
                "class_type": "CLIPTextEncode",
                "inputs": {"clip": ["4", 1], "text": negative},
            },
            "8": {
                "class_type": "VAEDecode",
                "inputs": {"samples": ["3", 0], "vae": ["4", 2]},
            },
            "9": {
                "class_type": "PreviewImage",
                "inputs": {"images": ["8", 0]},
            },
        }
        if latent_node is None:
            workflow["5"] = {
                "class_type": "EmptyLatentImage",
                "inputs": {"batch_size": 1, "height": height, "width": width},
            }
        return workflow

    # {
    # 責務: [ _load_workflow: ファイルからAPI形式ワークフローを読み込む ]
    # 処理: [ 1: JSONを読み込む, 2: オブジェクトでなければ例外にする, 3: エディタ形式ならAPI形式へ変換する, 4: 変換不要なら複製して返す ]
    # 引数: [ path: ワークフローファイルのパス ]
    # 戻り値: [ workflow: API形式のワークフロー辞書 ]
    # エラー: [ ValueError: JSONがオブジェクトでない場合 ]
    # 副作用: [ ファイル: 指定パスを読み込む ]
    # }
    @staticmethod
    def _load_workflow(path):
        with Path(path).open(encoding="utf-8") as source:
            workflow = json.load(source)
        if not isinstance(workflow, dict):
            raise ValueError("ComfyUIフローはAPI形式のJSONオブジェクトで指定してください")
        if isinstance(workflow.get("nodes"), list):
            workflow = ComfyUIClient._expand_single_subgraph(workflow)
            return ComfyUIClient._editor_workflow_to_api(workflow)
        return copy.deepcopy(workflow)

    # {
    # 責務: [ _expand_single_subgraph: 唯一のsubgraphノードを展開した平坦なworkflowへ変換する ]
    # 処理: [ 1: ノードが1つでsubgraph定義があるか確認する, 2: subgraphのノードとリンクを複製する, 3: モデル名などの既知の値を補正する, 4: 出力用SaveImageを追加して返す ]
    # 引数: [ workflow: エディタ形式のworkflow ]
    # 戻り値: [ workflow: 展開後のworkflow、展開不要なら元の値 ]
    # }
    @staticmethod
    def _expand_single_subgraph(workflow):
        definitions = workflow.get("definitions", {})
        subgraphs = definitions.get("subgraphs", []) if isinstance(definitions, dict) else []
        nodes = workflow.get("nodes", [])
        if len(nodes) != 1 or not isinstance(subgraphs, list): return workflow
        subgraph = next((item for item in subgraphs if item.get("id") == nodes[0].get("type")), None)
        if not isinstance(subgraph, dict) or not isinstance(subgraph.get("nodes"), list): return workflow
        expanded, links = copy.deepcopy(subgraph["nodes"]), []
        for link in subgraph.get("links", []):
            if isinstance(link, dict) and link.get("origin_id", 0) >= 0: links.append([link["id"], link["origin_id"], link["origin_slot"], link["target_id"], link["target_slot"], link.get("type", "*")])
        for node in expanded:
            values = node.get("widgets_values", [])
            if node.get("type") == "CLIPLoader" and values and values[0] == "qwen_3_06b_base.safetensors": values[1] = "qwen_image"
            if node.get("type") == "UNETLoader" and values and values[0] == "anima-base-v1.0.safetensors": values[0] = "anima_baseV10.safetensors"
            if node.get("type") == "KSampler" and len(values) >= 7:
                node["widgets_values"] = [values[0], values[2], values[3], values[4], values[5], values[6]]
        expanded.append({"id":999,"type":"SaveImage","inputs":[{"name":"images","link":82},{"name":"filename_prefix","widget":{"name":"filename_prefix"}}],"widgets_values":["KadokaTools/Anima"]})
        links.append([1000,8,0,999,0,"IMAGE"])
        return {"nodes":expanded,"links":links}

    # {
    # 責務: [ _editor_workflow_to_api: エディタ形式のnodesとlinksをAPI形式の辞書へ変換する ]
    # 処理: [ 1: リンクをIDで索引化する, 2: ノードごとにclass_typeを設定する, 3: 接続入力をリンク元へ結び付ける, 4: widget値を入力名へ順に割り当てる, 5: ノードIDをキーにした辞書を返す ]
    # 引数: [ workflow: エディタ形式のworkflow ]
    # 戻り値: [ converted: API形式のワークフロー辞書 ]
    # }
    @staticmethod
    def _editor_workflow_to_api(workflow):
        links = {link[0]: link for link in workflow.get("links", []) if isinstance(link, list) and len(link) >= 5}
        converted = {}
        for node in workflow["nodes"]:
            node_id = str(node["id"])
            inputs = {}
            widget_values = iter(node.get("widgets_values", []))
            for item in node.get("inputs", []):
                name = item.get("name")
                if not name:
                    continue
                if item.get("link") is not None and item["link"] in links:
                    link = links[item["link"]]
                    inputs[name] = [str(link[1]), link[2]]
                elif "widget" in item:
                    try:
                        inputs[name] = next(widget_values)
                    except StopIteration:
                        pass
            converted[node_id] = {"class_type": node["type"], "inputs": inputs, "_meta": {"title": node.get("title", "")}}
        return converted

    # {
    #   責務: [model_inputs: ComfyUI workflowからモデル選択入力を取り出す]
    #   処理: [1: workflowを読み込む, 2: モデル名入力をid・label・value形式で返す]
    #   引数: [cls: ComfyUIClient, workflow_path: workflowファイルのパス]
    #   戻り値: [list[WorkflowModelInput]: workflow内のモデル入力]
    # }
    @classmethod
    def model_inputs(cls, workflow_path: str | Path) -> list[WorkflowModelInput]:
        """フローにあるモデル選択入力を、ノードIDつきで返す。"""
        workflow = cls._load_workflow(workflow_path)
        result: list[WorkflowModelInput] = []
        pattern = re.compile(r"(?:ckpt|unet|vae|clip|model)_name(?:_\d+)?$", re.IGNORECASE)
        for node_id, node in workflow.items():
            if not isinstance(node, dict):
                continue
            inputs = node.get("inputs", {})
            if not isinstance(inputs, dict):
                continue
            title = str(node.get("_meta", {}).get("title") or node.get("class_type") or node_id)
            for name, value in inputs.items():
                if pattern.fullmatch(name):
                    result.append({"id": f"{node_id}:{name}", "label": f"{title} / {name}", "value": str(value)})
        return result

    # {
    # 責務: [ _apply_parameters: 読み込んだワークフローへ今回の生成パラメータを反映する ]
    # 処理: [ 1: 各ノードの入力を走査する, 2: モデル上書き指定を優先して適用する, 3: チェックポイント・UNET・プロンプト・KSampler・latentの値を設定する ]
    # 引数: [ workflow: 反映先のワークフロー, prompt: 正プロンプト, negative: 負プロンプト, checkpoint: モデル名, steps: ステップ数, cfg: CFG値, sampler: sampler表示名, width: 画像幅, height: 画像高さ, model_overrides: ノード入力ごとの上書き値 ]
    # 戻り値: []
    # 副作用: [ workflow: 引数のワークフロー辞書を直接書き換える ]
    # }
    @staticmethod
    def _apply_parameters(workflow, prompt, negative, checkpoint, steps, cfg, sampler, width, height, model_overrides=None):
        model_overrides = model_overrides or {}
        clip_nodes = [node for node in workflow.values() if isinstance(node, dict) and node.get("class_type") == "CLIPTextEncode"]
        clip_index = 0
        for node_id, node in workflow.items():
            if not isinstance(node, dict):
                continue
            kind = node.get("class_type")
            inputs = node.get("inputs", {})
            if not isinstance(inputs, dict):
                continue
            for name in tuple(inputs):
                field_id = f"{node_id}:{name}"
                if field_id in model_overrides and model_overrides[field_id]:
                    inputs[name] = model_overrides[field_id]
            if kind == "CheckpointLoaderSimple" and "ckpt_name" in inputs and f"{node_id}:ckpt_name" not in model_overrides: inputs["ckpt_name"] = checkpoint
            elif kind == "UNETLoader" and "unet_name" in inputs and f"{node_id}:unet_name" not in model_overrides and not str(inputs["unet_name"]).startswith("anima_"):
                inputs["unet_name"] = checkpoint
            elif kind == "CLIPTextEncode" and "text" in inputs:
                marker = str(node.get("_meta", {})).lower()
                inputs["text"] = negative if "negative" in marker else (prompt if clip_index == 0 else negative)
                clip_index += 1
            elif kind == "KSampler":
                inputs.update({"steps": steps, "cfg": cfg, "sampler_name": ComfyUIClient.sampler_name(sampler), "seed": secrets.randbelow(2**63)})
            elif kind == "EmptyLatentImage":
                inputs.update({"width": width, "height": height, "batch_size": 1})

    # {
    # 責務: [ _apply_vae_selection: 指定VAEを全VAE利用ノードへ接続する ]
    # 処理: [ 1: VAE名が空なら何もしない, 2: 既存のVAELoaderを使うか新規に追加する, 3: VAEDecode・VAEEncode系の入力をloaderへ接続する, 4: 接続先がなければ例外にする ]
    # 引数: [ workflow: 反映先のワークフロー, vae_name: 選択するVAE名 ]
    # 戻り値: []
    # エラー: [ ValueError: VAEを接続できるノードがない場合 ]
    # 副作用: [ workflow: 引数のワークフロー辞書を直接書き換える ]
    # }
    @staticmethod
    def _apply_vae_selection(workflow, vae_name):
        """Apply an explicit VAE to every VAE consumer in an API-format graph."""
        if not vae_name:
            return
        loaders = [(str(node_id), node) for node_id, node in workflow.items()
                   if isinstance(node, dict) and node.get("class_type") == "VAELoader"]
        if loaders:
            for _, node in loaders:
                node.setdefault("inputs", {})["vae_name"] = vae_name
            loader_id = loaders[0][0]
        else:
            numeric_ids = [int(node_id) for node_id in workflow if str(node_id).isdigit()]
            loader_id = str(max(numeric_ids, default=0) + 1)
            workflow[loader_id] = {"class_type": "VAELoader", "inputs": {"vae_name": vae_name}}
        consumers = 0
        for node in workflow.values():
            if not isinstance(node, dict) or node.get("class_type") not in {"VAEDecode", "VAEEncode", "VAEEncodeTiled"}:
                continue
            inputs = node.setdefault("inputs", {})
            if "vae" in inputs:
                inputs["vae"] = [loader_id, 0]
                consumers += 1
        if consumers == 0:
            raise ValueError("選択VAEを接続できるVAEEncode/VAEDecodeノードがフローにありません")

    # {
    # 責務: [ txt2img: テキストから画像を生成し、画像のバイト列を返す ]
    # 処理: [ 1: フローファイルがあれば読み込み、無ければ既定ワークフローを組み立てる, 2: 生成パラメータを反映する, 3: hires fixが有効ならアップスケールと2段目のサンプリングを追加する, 4: VAEを接続する, 5: キューへ送り画像を取得する ]
    # 引数: [ prompt: 正プロンプト, negative: 負プロンプト, checkpoint: モデル名, steps: ステップ数, cfg: CFG値, sampler: sampler表示名, width: 画像幅, height: 画像高さ, stop_event: 停止要求Event（省略可）, enable_hr: hires fixを使うか, hr_scale: hires倍率, hr_upscaler: アップスケーラー名, hr_second_pass_steps: 2段目のステップ数, denoising_strength: 2段目のノイズ除去強度, workflow_path: 使用するフローのパス（省略可）, model_overrides: ノード入力ごとの上書き値, vae_name: 使用するVAE名 ]
    # 戻り値: [ image: 画像のバイト列（停止時はNone） ]
    # エラー: [ ValueError: hires fixでupscalerが未指定の場合, RuntimeError: 生成に失敗した場合, TimeoutError: 制限時間を超えた場合 ]
    # 副作用: [ 通信: ComfyUIへ生成要求を送る ]
    # }
    def txt2img(
        self,
        prompt,
        negative,
        checkpoint,
        steps,
        cfg,
        sampler,
        width,
        height,
        stop_event=None,
        *,
        enable_hr=False,
        hr_scale=1.5,
        hr_upscaler="",
        hr_second_pass_steps=20,
        denoising_strength=0.7,
        workflow_path=None,
        model_overrides=None,
        vae_name="",
    ):
        workflow_path = workflow_path or (self.DEFAULT_WORKFLOW_PATH if self.DEFAULT_WORKFLOW_PATH.is_file() else None)
        workflow = self._load_workflow(workflow_path) if workflow_path else self._workflow(
            prompt,
            negative,
            checkpoint,
            steps,
            cfg,
            sampler,
            width,
            height,
        )
        if workflow_path:
            self._apply_parameters(workflow, prompt, negative, checkpoint, steps, cfg, sampler, width, height, model_overrides)
        if enable_hr:
            if not hr_upscaler or hr_upscaler == "None":
                raise ValueError("ComfyUIでhires fixを使う場合はupscalerモデルを選択してください")
            target_width = max(8, int(width * hr_scale) // 8 * 8)
            target_height = max(8, int(height * hr_scale) // 8 * 8)
            workflow.update({
                "13": {
                    "class_type": "UpscaleModelLoader",
                    "inputs": {"model_name": hr_upscaler},
                },
                "14": {
                    "class_type": "ImageUpscaleWithModel",
                    "inputs": {"image": ["8", 0], "upscale_model": ["13", 0]},
                },
                "15": {
                    "class_type": "ImageScale",
                    "inputs": {
                        "crop": "disabled",
                        "height": target_height,
                        "image": ["14", 0],
                        "upscale_method": "lanczos",
                        "width": target_width,
                    },
                },
                "16": {
                    "class_type": "VAEEncode",
                    "inputs": {"pixels": ["15", 0], "vae": ["4", 2]},
                },
                "17": {
                    "class_type": "KSampler",
                    "inputs": {
                        "cfg": cfg,
                        "denoise": denoising_strength,
                        "latent_image": ["16", 0],
                        "model": ["4", 0],
                        "negative": ["7", 0],
                        "positive": ["6", 0],
                        "sampler_name": self.sampler_name(sampler),
                        "scheduler": self.scheduler_name(sampler),
                        "seed": secrets.randbelow(2**63),
                        "steps": max(1, int(hr_second_pass_steps)),
                    },
                },
                "18": {
                    "class_type": "VAEDecode",
                    "inputs": {"samples": ["17", 0], "vae": ["4", 2]},
                },
            })
            workflow["9"]["inputs"]["images"] = ["18", 0]
        self._apply_vae_selection(workflow, vae_name)
        return self._queue_and_fetch(workflow, stop_event)

    # {
    # 責務: [ img2img: 入力画像を送信し、画像から画像への生成結果を返す ]
    # 処理: [ 1: 入力画像をComfyUIへアップロードする, 2: latent入力付きのワークフローを組み立てる, 3: LoadImageとリサイズ・VAEEncodeを追加する, 4: VAEを接続する, 5: キューへ送り画像を取得する ]
    # 引数: [ image_path: 入力画像のパス, prompt: 正プロンプト, negative: 負プロンプト, checkpoint: モデル名, steps: ステップ数, cfg: CFG値, sampler: sampler表示名, denoise: ノイズ除去強度, width: 画像幅, height: 画像高さ, stop_event: 停止要求Event（省略可）, vae_name: 使用するVAE名 ]
    # 戻り値: [ image: 画像のバイト列（停止時はNone） ]
    # 副作用: [ 通信: ComfyUIへ画像をアップロードし生成要求を送る ]
    # }
    def img2img(
        self,
        image_path,
        prompt,
        negative,
        checkpoint,
        steps,
        cfg,
        sampler,
        denoise,
        width,
        height,
        stop_event=None,
        *,
        vae_name="",
    ):
        upload_name = f"kadoka_{secrets.token_hex(8)}{image_path.suffix.lower()}"
        with image_path.open("rb") as source:
            upload_response = requests.post(
                f"{self.base_url}/upload/image",
                files={"image": (upload_name, source, "application/octet-stream")},
                data={"overwrite": "true", "type": "input"},
                timeout=120,
            )
        upload_response.raise_for_status()
        uploaded = upload_response.json()
        uploaded_name = uploaded.get("name", upload_name)
        if uploaded.get("subfolder"):
            uploaded_name = f"{uploaded['subfolder']}/{uploaded_name}"

        workflow = self._workflow(
            prompt,
            negative,
            checkpoint,
            steps,
            cfg,
            sampler,
            0,
            0,
            denoise=denoise,
            latent_node=["11", 0],
        )
        workflow["10"] = {
            "class_type": "LoadImage",
            "inputs": {"image": uploaded_name},
        }
        workflow["12"] = {
            "class_type": "ImageScale",
            "inputs": {
                "crop": "disabled",
                "height": height,
                "image": ["10", 0],
                "upscale_method": "lanczos",
                "width": width,
            },
        }
        workflow["11"] = {
            "class_type": "VAEEncode",
            "inputs": {"pixels": ["12", 0], "vae": ["4", 2]},
        }
        self._apply_vae_selection(workflow, vae_name)
        return self._queue_and_fetch(workflow, stop_event)
