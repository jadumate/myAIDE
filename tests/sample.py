"""Sample used to verify reindentation (A3)."""


def load_scores(rows):
    scores = []
    for row in rows:
        if row.get("score") is not None:
            scores.append(int(row["score"]))
    return scores


def average(scores):
    total = 0
    for s in scores:
        total = total + s
    return total / len(scores)


if __name__ == "__main__":
    rows = [{"score": 90}, {"score": 80}, {"score": None}]
    print(average(load_scores(rows)))
