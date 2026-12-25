# How it was tested

| What | How |
| --- | --- |
| Reading the file | The original archive is checked against its fingerprint. Two separate programs read it, and both have to find the same 2,286,884 counts in 32,738 genes and 2,700 cells. |
| The numbers | `scripts/verify_reference.py` shares no code with the app. It works out the averages, the measurements and the patches again in a different way, and compares them. |
| The garden page | Every gene count is compared with the original file. The fences at all 11 settings are compared with scikit-learn, and the ones at 7 match the saved study cell for cell. |
| The pipeline | The same steps run in Nextflow. Running it twice reuses all six steps, changing the reach reuses five, and a damaged file stops it without touching the last good result. |
| Losing its owner | If the app is killed in the middle of a run, the worker it started has to stop by itself. |
| In the browser | A cell is looked up, a gene is searched, a new run is started and a bad one is refused, at desktop and phone width. |

## What this doesn’t show

Matching numbers mean the maths is right. They don’t prove that the patches are real kinds of cells, or that another person’s blood would look the same.
