# Business-Entity-Resolution
# Business Entity Resolution Using Machine Learning

## 1. Project Overview

Business Entity Resolution (ER) is the process of identifying records from different data sources that refer to the same real-world business.

Business information can contain inconsistent names, spelling mistakes, abbreviations, different address formats, and missing information. This project aims to develop a machine learning pipeline that identifies matching businesses across three independent data sources.

**Main objective:** Build an efficient and reliable system that finds matching business records while minimizing incorrect matches.

## 2. Current Learning Progress

I am developing this project from the fundamentals, focusing on the essential machine learning concepts required to build a practical solution.

### Concepts Learned

- **Data cleaning:** Preparing raw data and handling inconsistencies.
- **Normalization:** Standardizing text formats to make comparisons easier.
- **Entity resolution:** Identifying records that represent the same real-world entity.
- **Supervised learning:** Training a model using examples with known correct answers.
- **Labels:** Representing the expected result of a pair comparison, such as `1 = Match` and `0 = No Match`.
- **String similarity:** Measuring how similar two text strings are.
- **Levenshtein distance:** Measuring the minimum number of character insertions, deletions, or replacements required to transform one string into another.
- **Jaccard similarity:** Measuring the overlap between two sets of words or tokens.
- **TF-IDF:** Converting text into numerical vectors while assigning weights based on word importance within a collection of documents.
- **Cosine similarity:** Measuring the similarity between numerical vectors.
- **Features:** Numerical or categorical signals used by a machine learning model to make predictions.
- **Confusion matrix:** Summarizing prediction outcomes using true positives, false positives, true negatives, and false negatives.
- **Precision and recall:** Evaluating the correctness of predicted matches and the proportion of actual matches identified.
- **F0.5 score:** An evaluation metric that gives more importance to precision than recall.

## 3. Planned Machine Learning Pipeline

The following is the proposed workflow. Each stage will be implemented and tested progressively.

1. **Data loading:** Load the provided training and test files in TSV format.
2. **Data inspection and cleaning:** Understand the columns, missing values, inconsistencies, and data quality.
3. **Normalization:** Standardize business names, addresses, and other relevant text without losing useful information.
4. **Candidate generation / Blocking:** Reduce the number of business pairs that need detailed comparison.
5. **Similarity feature engineering:** Calculate useful comparison signals for each candidate pair.
6. **Model training:** Train a supervised machine learning model using labeled training examples.
7. **Prediction and thresholding:** Estimate match likelihood and decide whether each candidate pair should be classified as a match.
8. **Evaluation:** Measure performance using precision, recall, and F0.5 on held-out validation data.
9. **Experimentation and improvement:** Compare approaches, inspect errors, and improve blocking, features, and model settings.
10. **Output generation:** Produce the required matching results and candidate-pair files in the specified TSV format.

## 4. Understanding Blocking and Features

These are two different stages of the pipeline.

### Blocking — Which pairs should we compare?

Blocking reduces the search space by generating a smaller set of plausible matching candidates.

For example, country information or selected name-based rules may help identify candidate records. However, blocking must be designed carefully so that genuine matches are not accidentally discarded.

### Similarity Features — How similar are the candidate pairs?

For each candidate pair, we can calculate separate signals, such as:

| Feature | Purpose |
|---|---|
| Name similarity | Measures similarity between business names |
| Address similarity | Measures similarity between business addresses |
| Levenshtein-based similarity | Captures small spelling and character differences |
| Jaccard similarity | Captures overlap between tokens |
| TF-IDF cosine similarity | Compares weighted text representations |
| Country comparison | Indicates whether the country values agree |

These features describe a **pair of records**, not an individual business in isolation.

The feature values are not automatically added together to obtain a final percentage. A trained model can learn how to use these signals together.

## 5. Planned Model Experiments

The model choice has not yet been finalized. Possible starting points include:

- **Logistic Regression:** A simple baseline that estimates match probabilities.
- **Decision Tree:** Learns decision rules from the features.
- **Random Forest:** Combines predictions from multiple decision trees.
- **Gradient Boosting:** Builds models sequentially to improve predictions.

The initial plan is to establish a baseline, evaluate it, and compare alternatives rather than using every algorithm at once.

## 6. Evaluation Strategy

The project will use a held-out validation split from the labeled training data.

- **Precision:** Of all predicted matches, how many are correct?
- **Recall:** Of all actual matches, how many did the system find?
- **F0.5:** Combines precision and recall while emphasizing precision.

The F0.5 formula is:

`F0.5 = (1.25 × Precision × Recall) / (0.25 × Precision + Recall)`

A high precision score helps avoid incorrectly merging different businesses. Recall remains important because the system should also identify genuine matches.

The final test data does not include ground-truth matching labels, so it cannot be used directly to calculate the model's true precision, recall, or F0.5.

## 7. Current Stage and Next Steps

**Current stage: Learning the pipeline fundamentals and planning the implementation.**

The immediate next steps are:

1. Review the existing project code and identify which stages have already been implemented.
2. Understand the current data-cleaning and normalization logic.
3. Inspect how candidate pairs are generated.
4. Learn how to represent candidate pairs as similarity features.
5. Prepare a labeled training and validation dataset.
6. Train a baseline model and evaluate its performance.

The exact implementation status and achieved performance metrics will be documented after inspecting and testing the current code.

## 8. Important Design Principles

- Keep data preparation, blocking, feature generation, training, and evaluation as separate, understandable stages.
- Avoid comparing every record against every other record when a suitable blocking strategy can reduce the workload.
- Do not confuse similarity scores with model-predicted probabilities.
- Do not assume that a high similarity score guarantees that two records represent the same business.
- Avoid data leakage between training and validation.
- Preserve valid matches during blocking and evaluate the quality of the candidate-generation stage.
- Use only the datasets and information permitted by the project rules.

## 9. Project Goal

The goal is to build a reproducible, efficient, and well-evaluated entity resolution pipeline while understanding the purpose of each component—not merely producing code that works.

The project will be developed incrementally, with implementation details, experiments, and verified results added to this README as progress continues.
