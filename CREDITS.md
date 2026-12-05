# Credits

Everything StepAhead reuses: code, models, data and ideas.

## Data
- **Daphnet Freezing of Gait dataset**, UCI Machine Learning Repository
  (https://archive.ics.uci.edu/dataset/245/daphnet+freezing+of+gait). Recorded at the Laboratory for Gait and
  Neurodynamics, Tel Aviv Sourasky Medical Center, with the Wearable Computing Laboratory, ETH Zurich.
  Required citation: M. Bächlin, M. Plotnik, D. Roggen, I. Maidan, J. M. Hausdorff, N. Giladi and G. Tröster,
  "Wearable Assistant for Parkinson's Disease Patients With the Freezing of Gait Symptom",
  IEEE Transactions on Information Technology in Biomedicine, 14(2), March 2010, pp. 436-446.
  Used to train and evaluate the freeze model (ml/).

## Methods
- **Freeze index**: S. T. Moore, H. G. MacDougall and W. G. Ondo, "Ambulatory monitoring of freezing of gait
  in Parkinson's disease", Journal of Neuroscience Methods, 167(2), 2008, pp. 340-348.
  Used for the baseline detector (ml/features.py, shin firmware).

## Software
- NumPy, SciPy, pandas, matplotlib, scikit-learn, TensorFlow (ml/).

## AI assistance
- Parts of the code and documentation were written with AI assistance (Claude).
