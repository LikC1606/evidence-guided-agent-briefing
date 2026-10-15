"""Independent Poisson reference using only the public PDE specification."""

import numpy as np
import sympy as sp
import ufl
from dolfinx import fem, geometry, mesh
from dolfinx.fem.petsc import LinearProblem
from mpi4py import MPI
from petsc4py import PETSc


def solve(case_spec):
    if case_spec["pde"]["type"] != "poisson" or case_spec["domain"]["type"] != "unit_square":
        raise ValueError("This admission reference supports unit-square Poisson only")
    resolution, degree = 120, 1
    domain = mesh.create_unit_square(MPI.COMM_WORLD, resolution, resolution)
    space = fem.functionspace(domain, ("Lagrange", degree))
    trial, test = ufl.TrialFunction(space), ufl.TestFunction(space)
    sx, sy = sp.symbols("x y")

    def field(expression):
        evaluate = sp.lambdify((sx, sy), sp.sympify(expression, locals={"x": sx, "y": sy}), "numpy")
        result = fem.Function(space)
        result.interpolate(lambda points: np.broadcast_to(evaluate(points[0], points[1]), (points.shape[1],)))
        return result

    forcing = field(case_spec["pde"]["source_term"])
    boundary = field(case_spec["bc"]["dirichlet"]["value"])
    coefficient = case_spec["pde"]["coefficients"]["kappa"]
    if coefficient.get("type") != "constant":
        raise ValueError("This admission reference supports constant kappa only")
    kappa = fem.Constant(domain, PETSc.ScalarType(coefficient["value"]))
    facets = mesh.locate_entities_boundary(domain, domain.topology.dim - 1,
                                           lambda points: np.ones(points.shape[1], dtype=bool))
    dofs = fem.locate_dofs_topological(space, domain.topology.dim - 1, facets)
    bc = fem.dirichletbc(boundary, dofs)
    problem = LinearProblem(
        kappa * ufl.inner(ufl.grad(trial), ufl.grad(test)) * ufl.dx,
        forcing * test * ufl.dx, bcs=[bc], petsc_options_prefix="egab_reference_",
        petsc_options={"ksp_type": "cg", "pc_type": "hypre", "ksp_rtol": 1e-10,
                       "ksp_error_if_not_converged": True},
    )
    solution = problem.solve()
    solution.x.scatter_forward()
    grid = case_spec["output"]["grid"]
    xmin, xmax, ymin, ymax = grid["bbox"]
    xx, yy = np.meshgrid(np.linspace(xmin, xmax, grid["nx"]),
                          np.linspace(ymin, ymax, grid["ny"]))
    points = np.column_stack((xx.ravel(), yy.ravel(), np.zeros(xx.size)))
    tree = geometry.bb_tree(domain, domain.topology.dim)
    possible = geometry.compute_collisions_points(tree, points)
    collisions = geometry.compute_colliding_cells(domain, possible, points)
    cells = np.array([collisions.links(i)[0] if len(collisions.links(i)) else -1
                      for i in range(len(points))], dtype=np.int32)
    if np.any(cells < 0):
        raise ValueError("A prescribed unit-square evaluation point is missing")
    values = solution.eval(points, cells).reshape(grid["ny"], grid["nx"])
    return {"u": values, "solver_info": {"mesh_resolution": resolution,
            "element_degree": degree, "ksp_type": "cg", "pc_type": "hypre", "rtol": 1e-10}}
