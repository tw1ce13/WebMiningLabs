"""Факты для качественного разбора нескольких профилей из тестовой части."""
from data import CONFIG


def examples(train, targets, movies, predictions, users, k):
    titles = movies.set_index("movieId").title
    rows = []
    for uid in users:
        history = train.loc[train.userId == uid].sort_values("timestamp")
        likes = history.loc[history.rating >= CONFIG["positive_rating"], "movieId"]
        entry = {
            "user_id": int(uid), "history_count": len(history),
            "last_liked_titles": titles.loc[likes.tail(5)].tolist(),
            "relevant_in_test": len(targets[uid]), "models": {},
        }
        for name, recs in predictions.items():
            entry["models"][name] = [
                dict(item, hit=item["movieId"] in targets[uid]) for item in recs[uid][:k]
            ]
        rows.append(entry)
    return rows
