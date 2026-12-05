# Fashionpedia segmentation training (Touka)

[日本語](FASHIONPEDIA_TRAINING.ja.md)

Summary: this pipeline trains a DeepLabV3 MobileNetV3 model that segments outer garments (Fashionpedia 46 classes plus background). It adds translucent-surface overlays to the training images, so the model learns garment boundaries under thin fabric. Training data is the user's responsibility and is never stored in the repository.

## Scope

- Targets: all clothing categories in the Fashionpedia annotations (for example T-shirts, shirts, dresses, pants, and skirts).
- Outputs: a class map per pixel, with the background as 0 and the 46 garment classes as 1 to 46. Each class has a probability.
- Out of scope: estimating or revealing anything under the garment, including underwear, body shape, skin, or nudity. Training labels never contain these.
- Out of scope: generating pixels for areas that no frame shows. Completion across video frames is allowed only when another frame shows the same area.

## Data placement

- Default dataset root: `user_data/input/image/dataset/fashionpedia/` (`images/train2020/`, `annotations/instances_attributes_train2020.json`).
- `user_data/input/` is excluded by `.gitignore`. Pass another path with `--dataset-root`.
- Check the license before use.

## Run

```text
python -m pip install torch torchvision pillow numpy
python train_fashionpedia_segmentation.py --epochs 8 --image-size 384 --batch-size 1
```

- The script uses CUDA when available and CPU otherwise. Run it in the same environment you develop in: a cloud environment trains there, and a local checkout trains on the local GPU.
- Model, metadata, and history are saved to `user_data/input/models/touka/fashionpedia_deeplabv3_mobilenetv3/`.
- Share the method and the code, not the trained weights or data.

## Tests

```text
python -m unittest test_fashionpedia_pipeline -v
```

The tests generate small temporary data. They are skipped when torch is not installed.

## Training screen design

### Terms (one role per folder)

| Name on screen | Role | Used in training |
|---|---|---|
| Training data types | Choose which kinds of data to learn from (checkboxes) | Only the selected kinds |
| Folder to make translucent | Clothing images. Translucent material is overlaid on them to create training images | Yes (source of synthetic data) |
| Translucent material reference folder | Samples of thin fabric (color, pattern, see-through level) | Yes (optional; material choice when synthesizing) |
| Target object reference folder | Shape samples of what Touka should emphasize | No (used only for the existing target presets) |

The existing "透過対象" (surface preset name) refers to the material type. It is easy to confuse with "Folder to make translucent", so we propose renaming it to "透過素材" (translucent material). This is a UI text change only; behavior does not change.

### Screen 1: choose training data types

```text
Training data types
[x] Clothing label data      Fashionpedia-format annotated images   count 12,400  status: OK
[x] Translucent synthetic    Overlay translucent material on images  count  -      status: folder not set
                             in the folder to make translucent
[ ] Video frame data         (not implemented; shown disabled)
```

- Each type shows its required folders, count, and status (OK / missing / not set).
- Selecting "Translucent synthetic" makes the folder to make translucent required.
- Types that are not implemented are shown disabled and cannot be selected.

### Screen 2: specify folders

```text
Folder to make translucent          [ D:/data/clothing ]  [Choose…]  3,200 images  annotations OK
Translucent material reference      [ not set ]           [Choose…]  optional (auto estimate only if empty)
Target object reference             [ not set ]           [Choose…]  not used for training
```

- Choosing a folder immediately shows the image count and whether annotations were found.
- If annotations are missing or in the wrong format, the reason is shown in red (for example, no annotation JSON).
- Recommend placing training data under `user_data/input/`. Warn if the folder is inside a tracked part of the repository.

### Screen 3: confirm and start

```text
Total training samples  12,400 + 3,200 = 15,600
Excluded (no annotation, broken image)  14
[ Start training ]
```

- Show the excluded count with reasons. Warn when the sample count is too small.
- When training starts, save the settings (selected types and folder paths) to the metadata under `user_data/input/models/touka/`.

### Rules

- The folder to make translucent and the reference folders are read-only. Generated images go to a work folder such as `user_data/output/`; originals are never changed.
- Label regions are only the outer garment. No type of data for labeling anything underneath clothing is provided.
- Saved settings contain only paths and counts. Images and trained weights are not included in the repository or in shared settings.

### Implementation status

- Screen: `scripts/tabs/touka_training.py` (tab name "Touka学習"). Inputs for types and folders; folder checks; saving the plan and requesting training.
- Validation and plan: `scripts/backend/touka_training_plan.py` (independent of Tkinter). Problems are returned as a list of messages.
- Trainer: `train_fashionpedia_segmentation.py --plan <plan JSON>`. Re-validates the plan; translucent ratio (both selected: 50%, synthetic only: 100%, clothing only: 0%); surface generated from translucent material reference images.
- Saved to: the plan at `user_data/input/models/touka/training_plan.json`; the plan is also included in the trained model's metadata.
- Not done yet: packaging the executable that runs training (`ToukaFashionpediaTraining`). Until it exists, the screen shows the manual command.
- Renaming "透過対象" to "透過素材" is only proposed; not applied.
