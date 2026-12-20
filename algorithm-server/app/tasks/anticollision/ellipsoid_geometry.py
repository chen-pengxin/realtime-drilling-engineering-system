"""Contact scale and Euclidean clearance of two covariance envelopes in NEV."""
import math

import numpy as np
from scipy.optimize import brentq, least_squares, minimize


def eigensystem(covariance):
    values, axes = np.linalg.eigh(covariance)
    tol = 32 * np.finfo(float).eps * np.max(np.abs(values))
    if values[0] < -tol:
        raise ValueError('位置协方差必须为半正定矩阵')
    return np.where(values > tol, values, 0.), axes


def support(covariance, normal):
    return math.sqrt(max(0., float(normal @ covariance @ normal)))


def contact_normal(delta, ca, cb):
    """Find the common supporting normal at uniform homothetic contact.

    The contact scale (before K) is the gauge of E_a + E_b. Its square is
    max_t t(1-t) dᵀ[(1-t)C_a + t C_b]⁻¹d. Whitening C_a+C_b turns this
    into a sum of concave scalar terms; the derivative has at most one zero.
    Singular endpoints are evaluated by their one-sided limits.
    """
    distance = np.linalg.norm(delta)
    if distance == 0.:
        return np.array([1., 0., 0.]), False
    values, axes = eigensystem(ca + cb)
    positive = values > 0.
    coords = axes.T @ delta
    outside = axes[:, ~positive] @ coords[~positive]
    outside_norm = np.linalg.norm(outside)
    if outside_norm > 64 * np.finfo(float).eps * distance:
        return outside / outside_norm, True
    white = axes[:, positive] / np.sqrt(values[positive])
    weights, rotation = np.linalg.eigh(white.T @ ca @ white)
    weights = np.clip(weights, 0., 1.)
    tol = 64 * np.finfo(float).eps
    a = np.where(weights < tol, 0., np.where(weights > 1. - tol, 1., weights))
    b = 1. - a
    transform = white @ rotation
    z = transform.T @ delta
    both = (a > 0.) & (b > 0.)
    left, right = a == 0., b == 0.
    slope = float(np.sum(z[right]**2) - np.sum(z[left]**2))

    def derivative(t):
        aa, bb = a[both], b[both]
        den = (1. - t) * aa + t * bb
        return slope + float(np.dot(z[both]**2, (aa*(1.-t)**2-bb*t*t)/den**2))

    if derivative(0.) <= 0. and np.any(z[left]):
        n = transform[:, left] @ z[left]
    elif derivative(1.) >= 0. and np.any(z[right]):
        n = transform[:, right] @ z[right]
    else:
        t = brentq(derivative, 0., 1., xtol=4*np.finfo(float).eps)
        den = (1.-t)*a + t*b
        n = transform @ np.divide(z, den, out=np.zeros_like(z), where=den > 0.)
    return n / np.linalg.norm(n), False


def ellipsoid_clearance(delta, ca, cb, k, certified_normal):
    """Euclidean distance between disjoint *unscaled* (at K) envelopes.

    Minimise |d - A x - B y| over two unit balls. Validate the result with
    the dual support gap, which is a lower bound for every unit direction.
    """
    def factor(c):
        eigenvalues, eigenvectors = eigensystem(c)
        return k * eigenvectors * np.sqrt(eigenvalues)

    a, b = factor(ca), factor(cb)
    shape = np.concatenate((a, b), axis=1)
    normal = certified_normal
    tolerance = 2e-8 * max(np.linalg.norm(delta), np.linalg.norm(shape), 1e-12)

    def initial_vector(f):
        v = f.T @ normal
        length = np.linalg.norm(v)
        return v / length if length else v

    x0 = np.r_[initial_vector(a), initial_vector(b)]

    def gap(direction):
        return float(direction @ delta) - np.linalg.norm(a.T @ direction) - np.linalg.norm(b.T @ direction)

    contact_lower = gap(normal)

    def bounds(x):
        return 1. - np.sum(x.reshape(2, 3)**2, axis=1)

    def bounds_jac(x):
        return -2. * np.array([np.r_[x[:3], np.zeros(3)], np.r_[np.zeros(3), x[3:]]])

    def verify(x):
        # Ensure a feasible primal bound even if the solver stops slightly
        # outside a ball. The residual direction gives the dual lower bound.
        x = x.reshape(2, 3)
        x = (x / np.maximum(1., np.linalg.norm(x, axis=1))[:, None]).ravel()
        residual = delta - shape @ x
        upper = np.linalg.norm(residual)
        if not upper:
            return None
        direction = residual / upper
        lower = max(gap(direction), contact_lower)
        if lower > 0. and upper - lower <= tolerance:
            return float(upper), direction
        return None

    initial = verify(x0)
    if initial is not None:
        return initial
    scale = max(np.linalg.norm(delta), np.linalg.norm(shape))
    mat, d = shape / scale, delta / scale

    def objective(x):
        point = mat @ x
        return float(point @ (.5*point - d)), mat.T @ (point - d)

    answer = minimize(objective, x0, jac=True, method='SLSQP',
                      constraints={'type': 'ineq', 'fun': bounds, 'jac': bounds_jac},
                      options={'ftol': 1e-18, 'maxiter': 150})
    result = verify(answer.x)
    if result is None:
        # The objective can converge before the normal does, especially near a
        # flat face of a degenerate ellipsoid. Polish the active-ball KKT
        # equations, then require the same independent distance certificate.
        hessian = mat.T @ mat
        linear = mat.T @ d
        for active in ((0, 1), (0,), (1,), ()):
            def system(state):
                x, multipliers = state[:6], state[6:]
                gradient = hessian @ x - linear
                constraints = []
                for ball, lam in zip(active, multipliers):
                    sl = slice(3*ball, 3*ball+3)
                    gradient[sl] += lam*x[sl]
                    constraints.append(.5*(x[sl] @ x[sl] - 1.))
                return np.r_[gradient, constraints]

            def jacobian(state):
                matrix = np.zeros((len(state), len(state)))
                matrix[:6,:6] = hessian
                for i, ball in enumerate(active):
                    sl = slice(3*ball, 3*ball+3)
                    matrix[sl,sl] += np.eye(3)*state[6+i]
                    matrix[sl,6+i] = matrix[6+i,sl] = state[sl]
                return matrix

            gradient = hessian @ answer.x - linear
            estimates = [max(0., -float(gradient[3*j:3*j+3] @ answer.x[3*j:3*j+3])) for j in active]
            polished = least_squares(system,np.r_[answer.x,estimates],jac=jacobian,
                                     gtol=1e-15,ftol=1e-15,xtol=1e-15,max_nfev=60)
            result = verify(polished.x[:6])
            if result is not None:
                break
    if result is None:
        raise ValueError('误差椭球最小间距未达到求解精度')
    return result
