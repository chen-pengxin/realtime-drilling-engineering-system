"""Explicit HTTP contracts for individual engineering methods."""
from fastapi import Request

from .schemas import CollisionNetworkInput, PlanningInput, SeparationFormulaInput
from .tasks.anticollision.collision_policy import (
    DISTANCE_METHODS, SF_CALCULATION_METHODS, separation_factor_value,
)
from .tasks.anticollision.evaluation import clean_json
from .tasks.replanning.algorithms import ALGORITHMS


def register_method_routes(app, scan_network, solve):
    def fixed_scan(field, method):
        def execute(payload: CollisionNetworkInput, request: Request):
            model = payload.error_model.model_copy(update={field: method})
            return scan_network(payload.model_copy(update={'error_model': model}), request)
        return execute

    def fixed_formula(formula):
        def execute(payload: SeparationFormulaInput):
            inputs = payload.model_dump(exclude={'well_group_id'})
            sf, clearance, boundary = separation_factor_value(**inputs, formula_model=formula)
            return clean_json({'sf_formula_model': formula, 'sf': sf, 'unbounded_sf': sf == float('inf'),
                               'distance_d': clearance, 'error_envelope_radius': boundary})
        return execute

    def fixed_solver(solver):
        def execute(payload: PlanningInput):
            return solve(payload.model_copy(update={'solver': solver}), fixed_solver=solver)
        return execute

    def register(path, handler, operation):
        app.add_api_route('/api/algorithm' + path, handler, methods=['POST'],
                          name=operation, operation_id=operation)

    for method in DISTANCE_METHODS:
        if method != 'all':
            register(f'/anti-collision/scan-method/{method}/network-scan', fixed_scan('distance_method', method),
                     f'scan_{method}')
    for method in SF_CALCULATION_METHODS:
        register(f'/anti-collision/sf-method/{method}/network-scan', fixed_scan('sf_calculation_method', method),
                 f'sf_{method}')
    for formula in ('sfs', 'sfe', 'sfwpts'):
        register(f'/anti-collision/formula/{formula}', fixed_formula(formula), f'formula_{formula}')
    for solver in ALGORITHMS:
        register(f'/trajectory-plan/solve/{solver}', fixed_solver(solver), f'solve_{solver.replace("-", "_")}')
