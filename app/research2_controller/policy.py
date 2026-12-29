"""Pure policy inputs, training-only initializers and delayed linear updates."""

from dataclasses import dataclass
from math import isfinite, log1p, sqrt
from typing import NamedTuple

import numpy as np

from app.adaptive.query_features import preprocess_query
from app.adaptive.query_features_v2 import FEATURE_NAMES_V2, lexical_features

from .budget import CREDITS, DIRECT, FOLLOWUPS

PROBE_NAMES = ("probe_count", "probe_missing", "probe_top", "probe_margin", "probe_mean",
               "probe_text_distinct_fraction", "optional_fraction", "prior_dense_service")
FEATURES = ("intercept", *FEATURE_NAMES_V2, *PROBE_NAMES)
QUERY_FEATURES = ("intercept", *FEATURE_NAMES_V2)
ORDER = tuple(FOLLOWUPS)


def raw_features(query, probe, scores, block, service):
    query_values = lexical_features(preprocess_query(query))
    top = scores[0] if scores else 0.0
    margin = scores[0] - scores[1] if len(scores) > 1 else 0.0
    average = sum(scores) / len(scores) if scores else 0.0
    transform = lambda value: np.sign(value) * log1p(abs(value))
    return (1.0, *query_values, len(scores), int(not scores),
            transform(top), transform(margin), transform(average),
            len({d.page_content for d in probe}) / max(1, len(probe)),
            block.extras / max(1, block.extra_limit), service["dense"])


def query_features(query):
    return (1.0, *lexical_features(preprocess_query(query)))


@dataclass(frozen=True)
class Example:
    partition: str
    action: str
    values: tuple[float, ...]
    target: float


@dataclass(frozen=True)
class Initialization:
    means: tuple[float, ...]
    scales: tuple[float, ...]
    weights: dict

    def transform(self, values):
        result = (np.asarray(values, dtype=float) - self.means) / self.scales
        if result.shape != (len(self.means),) or not np.isfinite(result).all():
            raise ValueError("Invalid policy feature vector")
        return result


def initialize(examples, actions, dimensions, ridge=10.0, prior=0.5, *, free_intercept=False):
    """Each initializer row has one training action and one bounded scalar target."""
    if dimensions < 1 or not isfinite(ridge) or ridge <= 0 or not 0 <= prior <= 1:
        raise ValueError("Invalid initializer settings")
    if any(e.partition != "train" or e.action not in actions or not 0 <= e.target <= 1 for e in examples):
        raise ValueError("Initializer accepts only authorized single-action training targets")
    matrix = np.array([e.values for e in examples], dtype=float).reshape(-1, dimensions)
    if not np.isfinite(matrix).all() or not (matrix[:, 0] == 1).all():
        raise ValueError("Invalid initializer feature matrix")
    means = matrix.mean(axis=0) if len(matrix) else np.zeros(dimensions)
    scales = matrix.std(axis=0) if len(matrix) else np.ones(dimensions)
    means[0] = 0
    scales[scales == 0] = 1
    scales[0] = 1
    matrix = (matrix - means) / scales
    anchor = np.zeros(dimensions)
    anchor[0] = prior
    regularizer = np.eye(dimensions) * ridge
    weights = {}
    for action in actions:
        selection = [i for i, e in enumerate(examples) if e.action == action]
        x = matrix[selection]
        y = np.array([examples[i].target for i in selection])
        if free_intercept and len(x):
            from sklearn.linear_model import Ridge
            fit = Ridge(alpha=ridge).fit(x[:, 1:], y)
            weights[action] = (float(fit.intercept_), *map(float, fit.coef_))
        else:
            weights[action] = tuple(np.linalg.solve(regularizer + x.T @ x,
                                                    regularizer @ anchor + x.T @ y))
    return Initialization(tuple(means), tuple(scales), weights)


class Choice(NamedTuple):
    action: str
    probability: float


@dataclass(frozen=True)
class Event:
    origin: int
    due: int
    action: str
    grade: float


@dataclass(frozen=True)
class Decision:
    time: int
    action: str
    features: tuple[float, ...]


@dataclass(frozen=True)
class Settings:
    name: str
    gamma: float = 0.95
    alpha: float = 0.1
    epsilon: float = 0.05
    regularizer: float = 1.0
    pace: float = 0.04
    pace_slope: float = 0.10
    service_price: float = 0.02
    cost_envelope: bool | None = None

    def __post_init__(self):
        variants = {"fixed-dense", "fixed-bm25", "fixed-hybrid", "query-ridge", "frozen",
                    "linucb", "discounted-linucb", "proposed"}
        if (self.name not in variants or not 0 < self.gamma <= 1 or not 0 <= self.epsilon <= 1
                or not all(isfinite(v) and v >= 0 for v in (self.alpha, self.pace, self.pace_slope,
                                                            self.service_price))
                or not isfinite(self.regularizer) or self.regularizer <= 0):
            raise ValueError("Invalid policy settings")

    @property
    def priced(self):
        if self.cost_envelope is not None:
            return self.cost_envelope
        return self.name in {"frozen", "linucb", "proposed"}

    @property
    def direct(self):
        return self.name in {"fixed-dense", "fixed-bm25", "fixed-hybrid", "query-ridge"}

    @property
    def online(self):
        return self.name in {"linucb", "discounted-linucb", "proposed"}


class Policy:
    def __init__(self, settings, initial):
        self.settings, self.initial = settings, initial
        self.actions = tuple(DIRECT) if settings.direct else ORDER
        dimension = len(initial.means)
        if (set(self.actions) != initial.weights.keys()
                or dimension != len(QUERY_FEATURES if settings.direct else FEATURES)):
            raise ValueError("Initializer and policy feature contract differ")
        self.time = 0
        self.matrices = {a: np.zeros((dimension, dimension)) for a in self.actions}
        self.vectors = {a: np.zeros(dimension) for a in self.actions}
        self.updated = set()

    def advance(self, time):
        if time != self.time + 1:
            raise ValueError("Policy clock must advance by exactly one")
        self.time = time
        if self.settings.online:
            for a in self.actions:
                self.matrices[a] *= self.gamma
                self.vectors[a] *= self.gamma

    @property
    def gamma(self):
        return 1.0 if self.settings.name == "linucb" else self.settings.gamma

    def update(self, event, decision):
        if (event.origin != decision.time or event.action != decision.action
                or not 0 < event.origin < self.time or not event.origin < event.due <= self.time
                or event.action not in self.actions or not 0 <= event.grade <= 1):
            raise ValueError("Feedback does not match a matured executed decision")
        if event.origin in self.updated or not self.settings.online:
            return False
        x = np.asarray(decision.features)
        if x.shape != self.vectors[event.action].shape or not np.isfinite(x).all():
            raise ValueError("Invalid decision features")
        weight = self.gamma ** (self.time - 1 - event.origin)
        self.matrices[event.action] += weight * np.outer(x, x)
        self.vectors[event.action] += weight * event.grade * x
        self.updated.add(event.origin)
        return True

    def choose(self, values, actions, block, service, *, uniform):
        settings = self.settings
        if not actions or set(actions) - set(self.actions) or not 0 <= uniform < 1:
            raise ValueError("Invalid selection input")
        fixed = {"fixed-dense": "D", "fixed-bm25": "B"}
        if settings.name in fixed:
            return Choice(fixed[settings.name], 1.0)
        if settings.name == "fixed-hybrid":
            p, q, n = block.position, block.extra_limit, block.size
            slot = p*q//n > (p-1)*q//n
            return Choice("F" if slot and "F" in actions else "B", 1.0)
        if settings.name == "query-ridge":
            predictions = {a: float(values @ self.initial.weights[a]) for a in actions}
            highest = max(predictions.values())
            winner = next(a for a in self.actions if a in predictions and highest - predictions[a] <= 1e-9)
            return Choice(winner, 1.0)
        penalty = 0.0
        if settings.priced:
            # Probe is already paid. Earlier arrivals, rather than the current probe, set target spend.
            target = block.extra_limit * (block.position - 1) / block.size
            penalty = max(0.0, settings.pace + settings.pace_slope
                          * (block.spent - target) / max(1, block.extra_limit))
        scores = {}
        for action in actions:
            prior = np.asarray(self.initial.weights[action])
            mean, bonus = float(values @ prior), 0.0
            if settings.online:
                v = self.matrices[action] + settings.regularizer * np.eye(len(values))
                b = self.vectors[action] + settings.regularizer * prior
                solved = np.linalg.solve(v, np.column_stack((b, values)))
                mean = float(values @ solved[:, 0])
                bonus = settings.alpha * sqrt(max(0.0, float(values @ solved[:, 1])))
            cost = sum(service[backend] for backend, _ in FOLLOWUPS[action])
            price = settings.service_price if settings.priced else 0.0
            scores[action] = np.clip(mean, 0, 1) + bonus - penalty*CREDITS[action] - price*cost
        best = max(actions, key=lambda a: (round(float(scores[a]), 12), -CREDITS[a], -ORDER.index(a)))
        epsilon = settings.epsilon if settings.online else 0.0
        choice = actions[min(int(uniform / epsilon * len(actions)), len(actions)-1)] if uniform < epsilon else best
        return Choice(choice, epsilon / len(actions) + (1-epsilon if choice == best else 0))

    def snapshot(self):
        return dict(time=self.time, matrices={a: v.tolist() for a, v in self.matrices.items()},
                    vectors={a: v.tolist() for a, v in self.vectors.items()}, updated=sorted(self.updated))

    def restore(self, state):
        self.time = state["time"]
        self.matrices = {a: np.asarray(v) for a, v in state["matrices"].items()}
        self.vectors = {a: np.asarray(v) for a, v in state["vectors"].items()}
        self.updated = set(state["updated"])
