# Smart Socks activity recognition demo

An independent 1D CNN example inspired by the Smart Socks project. It classifies level walking, stair ascent, and stair descent from three accelerometer axes on the right foot. The archived Smart Socks project reported **77.4%** test accuracy. The original training files and split could not be verified, so this example uses a different dataset and has its own evaluation.

## Run with the included synthetic dataset

Use Python with NumPy. From this folder, run:

```sh
python -m pip install numpy==2.3.5
python train.py synthetic_demo.zip --output synthetic_results.json
```

The [demo dataset](synthetic_demo.zip) contains 6,144 samples in 24 simulated recordings across eight simulated subjects. Each subject has one recording for each of the three activities. The generated signals use distinct waveform patterns to exercise the training and evaluation workflow. [Synthetic results](synthetic_results.json) describe software behavior on those generated patterns.

## Run the HuGaDB benchmark

1. Download the original HuGaDB v1 [HumanGaitDataBase.zip](https://media.githubusercontent.com/media/romanchereshnev/HuGaDB/master/HumanGaitDataBase.zip) from the [dataset authors](https://github.com/romanchereshnev/HuGaDB). Save the ZIP beside the script. The archive used here has SHA-256 `26ab06de5aed2eead220358f4d3fee5d0e7e7a79bb67e17657edf9b951daa13c`.
2. From this folder, run:

   ```sh
   python -m pip install numpy==2.3.5
   python train.py HumanGaitDataBase.zip --output results.json
   ```

The repository includes the [training script](train.py) and one run's aggregate HuGaDB results. Download the HuGaDB recordings from the authors' repository. Cite Chereshnev and Kertész-Farkas, [HuGaDB](https://arxiv.org/abs/1705.08506), when using their recordings.

## Method

- Use the right-foot accelerometer axes and activity labels 1, 3, and 4. Form 128-sample windows with a 64-sample stride entirely inside one recording and one continuous activity segment.
- Split by participant before training or evaluation: 12 for training, 3 for validation, and 3 for testing. Estimate scaling and class weights from the training split.
- Train a NumPy 1D convolutional layer with 24 filters, ReLU, global average and max pooling, and a three-class output. Select the epoch by validation macro F1 and score the held-out test set with the selected weights.

## Independent HuGaDB evaluation

**98.19% window-level test accuracy** and **0.971 macro F1** over **1,434 test windows from three held-out participants**. Rows below are actual labels and columns are predictions.

| Actual activity | Walking | Ascent | Descent | F1 |
| --- | ---: | ---: | ---: | ---: |
| Level walking | 1,072 | 15 | 6 | 0.988 |
| Stair ascent | 2 | 191 | 1 | 0.955 |
| Stair descent | 2 | 0 | 145 | 0.970 |

[Full run output and participant split](results.json). This is one fixed split of HuGaDB with overlapping evaluation windows within each record. It is a technical benchmark for activity recognition and has no clinical validation.
