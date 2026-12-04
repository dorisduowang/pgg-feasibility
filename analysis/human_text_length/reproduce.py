"""Length audit of a fixed, already viewed exploratory human-comment partition."""
from pathlib import Path
import argparse
import json
import sys
import hashlib
import platform
import numpy as np
import pandas as pd
import sklearn
from sklearn.cluster import KMeans
from sklearn.metrics import (adjusted_rand_score, silhouette_score, roc_auc_score,
                             balanced_accuracy_score, accuracy_score, log_loss, brier_score_loss)
from sklearn.preprocessing import SplineTransformer, StandardScaler
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import LogisticRegression

HERE = Path(__file__).resolve().parent

def fit(x):
    return KMeans(n_clusters=2, n_init=20, random_state=42).fit(x)

def oriented(labels, words):
    short = min(np.unique(labels), key=lambda a: np.median(words[labels == a]))
    return (labels != short).astype(int)

def held_out_predictions(words, sessions, target, cluster=None, balanced=False, fold_vectors=None):
    x = np.log1p(words).reshape(-1, 1)
    if cluster is not None or fold_vectors is not None:
        if cluster is None: cluster = np.zeros(len(words),dtype=int)
        x = np.column_stack([x, cluster])
    prediction = np.full(len(words), np.nan)
    for session in np.unique(sessions):
        test = sessions == session
        fold_x = x.copy()
        if fold_vectors is not None:
            fold_fit = fit(fold_vectors[~test])
            train_labels = fold_fit.labels_
            short = min(np.unique(train_labels), key=lambda a: np.median(words[~test][train_labels == a]))
            fold_x[~test,1] = (train_labels != short).astype(int)
            fold_x[test,1] = (fold_fit.predict(fold_vectors[test]) != short).astype(int)
        transform = ColumnTransformer(
            [("length", SplineTransformer(n_knots=4, degree=3, include_bias=False), [0])],
            remainder="passthrough",
        )
        model = make_pipeline(transform, StandardScaler(), LogisticRegression(
            C=1, class_weight="balanced" if balanced else None, max_iter=2000,
        ))
        model.fit(fold_x[~test], target[~test])
        prediction[test] = model.predict_proba(fold_x[test])[:, 1]
    assert np.isfinite(prediction).all()
    return prediction

def metrics(y, p):
    return {"auc": float(roc_auc_score(y,p)),
            "balanced_accuracy": float(balanced_accuracy_score(y,p>=0.5)),
            "accuracy": float(accuracy_score(y,p>=0.5)),
            "log_loss": float(log_loss(y,p)), "brier": float(brier_score_loss(y,p))}

def run():
    all_rows = pd.read_csv(HERE / "comments.csv")
    assert set(all_rows.columns) == {"message_id","experiment_code","participant_id","comment","comment_type","ideal","words","retained"}
    assert all_rows.message_id.is_unique
    assert np.array_equal(all_rows.words.to_numpy(),all_rows.comment.str.split().str.len().to_numpy())
    masked_text = all_rows.comment.str.replace(r"\d+(?:[.,]\d+)*"," amount ",regex=True)
    masked_text = masked_text.str.replace(r"\s+"," ",regex=True).str.strip()
    assert np.array_equal(all_rows.retained.to_numpy(),masked_text.ne("amount").to_numpy())
    vectors = np.load(HERE / "embeddings.npz")
    assert len(all_rows) == 433
    assert set(vectors.files) == {"original", "masked"}
    for name in vectors.files:
        assert vectors[name].shape == (433,384)
        assert np.allclose(np.linalg.norm(vectors[name],axis=1),1,atol=1e-5)
    keep = all_rows.retained.to_numpy(dtype=bool)
    rows = all_rows[keep].reset_index(drop=True)
    assert len(rows) == 363
    words = rows.words.to_numpy()
    sessions = rows.experiment_code.to_numpy()
    x = vectors["masked"][keep]
    y = oriented(fit(x).labels_, words)
    rows["cluster"] = y
    original = fit(vectors["original"][keep]).labels_
    length_pred = held_out_predictions(words, sessions, y, balanced=True)
    rng = np.random.default_rng(20261203)
    pairs = []
    for (session, count), part in rows.groupby(["experiment_code", "words"],sort=True):
        a = rng.permutation(part.index[part.cluster == 0])
        b = rng.permutation(part.index[part.cluster == 1])
        for short, long in zip(a,b):
            pairs.append({"pair": len(pairs)+1, "session": int(session), "words": int(count),
                          "short_row": int(short), "long_row": int(long)})
    matched = np.array([pair[k] for pair in pairs for k in ("short_row","long_row")], dtype=int)
    assert len(set(matched)) == len(matched)
    for pair in pairs:
        assert words[pair["short_row"]] == words[pair["long_row"]]
        assert sessions[pair["short_row"]] == sessions[pair["long_row"]]
    for group in (0,1):
        counts = sorted(words[matched][y[matched] == group])
        if group == 0: first = counts
        else: assert counts == first
    spline = SplineTransformer(n_knots=4, degree=3, include_bias=True).fit_transform(np.log1p(words).reshape(-1,1))
    residual = x.astype(float) - spline @ np.linalg.lstsq(spline, x, rcond=None)[0]
    residual_y = fit(residual).labels_
    technical = (rows.comment_type.to_numpy() == 2).astype(int)
    assert rows.comment_type.isin([0,1,2,3]).all()
    tech_length = held_out_predictions(words,sessions,technical)
    tech_cluster = held_out_predictions(words,sessions,technical,cluster=y)
    tech_train_cluster = held_out_predictions(words,sessions,technical,fold_vectors=x)
    semantic = {"label": "Original authors' technical comment code (2) versus other source codes",
                "length_only": metrics(technical,tech_length),
                "length_plus_pooled_fixed_cluster": metrics(technical,tech_cluster),
                "length_plus_training_fold_cluster": metrics(technical,tech_train_cluster),
                "per_session": []}
    for s in np.unique(sessions):
        m=sessions==s
        semantic["per_session"].append({"session":int(s),"n":int(m.sum()),
            "length_only":metrics(technical[m],tech_length[m]),
            "length_plus_pooled_fixed_cluster":metrics(technical[m],tech_cluster[m]),
            "length_plus_training_fold_cluster":metrics(technical[m],tech_train_cluster[m])})
    matched_profiles = []
    for group in (0,1):
        part = rows.iloc[matched].query("cluster == @group")
        matched_profiles.append({"cluster":group,"n":len(part),"median_words":float(part.words.median()),
            "source_type_counts": {str(int(k)):int(v) for k,v in part.comment_type.value_counts().sort_index().items()},
            "technical_share":float(part.comment_type.eq(2).mean())})
    sample = rows.iloc[matched].copy()
    sample = sample.iloc[rng.permutation(len(sample))].copy()
    sample["review_id"]=[f"R{i:03d}" for i in range(1,len(sample)+1)]
    coded = sample.merge(pd.read_csv(HERE / "assistant_reason_codes.csv"),on="review_id",validate="one_to_one")
    assert len(coded) == len(sample)
    assert coded.explicit_reason.isin(["yes","no","unclear"]).all()
    coding = {str(g):{label:int(sum((coded.cluster == g)&(coded.explicit_reason == label)))
                       for label in ("yes","no","unclear")} for g in (0,1)}
    result = {
        "status":"exploratory_existing_data_length_audit", "new_API_calls":0,
        "new_agent_decisions":0, "research_spend_usd":0,
        "rows":len(rows),"excluded_bare_numeric":int((~keep).sum()),"sessions":int(len(np.unique(sessions))),
        "replication": {"original_silhouette":float(silhouette_score(vectors["original"][keep],original)),
            "masked_silhouette":float(silhouette_score(x,y)),"original_masked_ARI":float(adjusted_rand_score(original,y)),
            "cluster_sizes":[int(sum(y==g)) for g in (0,1)],
            "median_words":[float(np.median(words[y==g])) for g in (0,1)]},
        "length_only_cluster_prediction":metrics(y,length_pred),
        "exact_session_and_word_matching": {"pairs":len(pairs),"retained":len(matched),"coverage":len(matched)/len(rows),
            "word_distribution_identical":True,"profiles":matched_profiles,
            "fixed_label_silhouette":float(silhouette_score(x[matched],y[matched]))},
        "residual_sensitivity": {"ARI_to_original_partition":float(adjusted_rand_score(y,residual_y)),
            "silhouette":float(silhouette_score(residual,residual_y)),
            "cluster_sizes":[int(sum(residual_y==g)) for g in (0,1)],
            "interpretation":"Pooled spline residualization is a descriptive representation sensitivity, not a causal correction or independent validation."},
        "independent_source_content_code_check":semantic,
        "assistant_matched_content_review": {
            "coder":"One assistant, review text without cluster, source type, outcomes or pairing; not independent human validation",
            "counts":coding,
            "scope":"Explicit reason presence only, not correctness, persuasion success, preference or strategy. Unclear stays separate.",
        },
        "versions":{"python":platform.python_version(),"numpy":np.__version__,"pandas":pd.__version__,"sklearn":sklearn.__version__},
        "input_hashes":{p:hashlib.sha256((HERE/p).read_bytes()).hexdigest() for p in ("comments.csv","embeddings.npz")},
    }
    return result, pairs, sample

def compare(expected,actual,path="summary"):
    if isinstance(expected,dict):
        assert expected.keys() == actual.keys(),path
        for key in expected:compare(expected[key],actual[key],path+"."+key)
    elif isinstance(expected,list):
        assert len(expected)==len(actual),path
        for i,(a,b) in enumerate(zip(expected,actual)):compare(a,b,f"{path}[{i}]")
    elif isinstance(expected,float):
        assert np.isclose(expected,actual,rtol=1e-6,atol=1e-8),(path,expected,actual)
    else:
        assert expected == actual,(path,expected,actual)

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write",action="store_true",help="Explicitly regenerate released summaries and matched-review tables")
    args=parser.parse_args()
    result,pairs,sample=run()
    if args.write:
        (HERE/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
        (HERE/"matched_pairs.json").write_text(json.dumps(pairs,indent=2)+"\n")
        sample[["review_id","comment"]].to_csv(HERE/"blind_content_review.csv",index=False)
        sample[["review_id","message_id","cluster","words","experiment_code"]].to_csv(HERE/"review_key.csv",index=False)
    else:
        expected=json.loads((HERE/"summary.json").read_text())
        # Numerical reproducibility is tested independently of the caller's Python version string.
        result["versions"]=expected["versions"]
        compare(expected,result)
        compare(json.loads((HERE/"matched_pairs.json").read_text()),pairs,"pairs")
    print(json.dumps({"verified":True,"comments":result["rows"],"exact_matched_pairs":len(pairs),
                      "new_API_calls":0,"new_agent_decisions":0,"research_spend_usd":0},indent=2))
