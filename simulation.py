import matplotlib.pyplot as plt
from beam import *
from cross_section import *
from constants import *

beam = Beam(BRIDGE_LENGTH, ELASTIC_MODULUS)

# these are all the values calculated
shear_max = Diagram(beam.simulation_list)
shear_min = Diagram(beam.simulation_list)
moment = Diagram(beam.simulation_list)
phi = Diagram(beam.simulation_list)
top_tensile = Diagram(beam.simulation_list)
bottom_tensile = Diagram(beam.simulation_list)
glue_shears: list[Diagram] = []
y_bar_shear: Diagram = Diagram(beam.simulation_list)
moment_constraints: list[float] = [] # moment constraints from local buckling of boards

train_len = 960
lightest_train_weight = 0.1333 # kN

def generate_load(lightest_freight_weight: float):
    # this function generates lists of forces to simulate train load
    loads = []

    # base case
    freight_weights = [lightest_freight_weight,
                       lightest_freight_weight,
                       lightest_freight_weight]

    # case 2
    '''freight_weights = [lightest_freight_weight * 1.39 * 1.1, 
                       lightest_freight_weight,
                       lightest_freight_weight * 1.1]'''

    # assume locomotive at start, lightest in middle, heavier at end
    length = 0

    for weight in freight_weights:
        length += 52
        loads.append(Force(-weight/2, -length))
        length += 176
        loads.append(Force(-weight/2, -length))
        length += 112 # initially 164, now 164 - 52 = 112

    return loads

def move_loads(pos: float, loads: list[Force]):
    # this function moves all loads forward slightly to simulate train moving
    for i in loads:
        i.pos += pos

def elementwise_max(a: list[float], b: list[float]):
    # this function keeps the maximum value of each element in two lists
    if len(a) == 0:
        return b[:]
    if len(b) == 0:
        return a[:]
    if len(a) != len(b):
        raise ValueError("lists have to be same length")
    return [max(x, y) for x, y in zip(a, b)]

def elementwise_min(a: list[float], b: list[float]):
    # this function keeps the minimum value of each element in two lists
    if len(a) == 0:
        return b[:]
    if len(b) == 0:
        return a[:]
    if len(a) != len(b):
        raise ValueError("lists have to be same length")
    return [min(x, y) for x, y in zip(a, b)]

def max_abs_list(a: list[float], b: list[float]):
    # this function keeps value with highest abs of each element in two lists
    if len(a) == 0:
        return b[:]
    if len(b) == 0:
        return a[:]
    if len(a) != len(b):
        raise ValueError("lists have to be same length")

    ans = []
    for i in range(len(a)):
        if abs(a[i]) > abs(b[i]):
            ans.append(a[i])
        else:
            ans.append(b[i])
    return ans

def run_train():
    # this function moves the train across the bridge and keeps the max value of all calculated values
    global beam
    global shear_max, shear_min, phi, moment, train_len, top_tensile, bottom_tensile
    global glue_shears, y_bar_shear, moment_constraints
    global lightest_train_weight

    loads = generate_load(lightest_train_weight)

    glue_shears = []
    for i in beam.cross_section.horizontal_glue_joints:
        glue_shears.append(Diagram(beam.simulation_list))

    for i in range(beam.length + train_len + 1):
        beam.clear_force()
        for j in loads:
            beam.add_force(j)

        beam.solve()

        shear_max.update_y_values(elementwise_max(beam.shear.y_values, shear_max.y_values))
        shear_min.update_y_values(elementwise_min(beam.shear.y_values, shear_min.y_values))
        moment.update_y_values(max_abs_list(beam.moment.y_values, moment.y_values))
        phi.update_y_values(max_abs_list(beam.phi.y_values, phi.y_values))
        top_tensile.update_y_values(max_abs_list(beam.top_tensile.y_values, top_tensile.y_values))
        bottom_tensile.update_y_values(max_abs_list(beam.bottom_tensile.y_values, bottom_tensile.y_values))
        y_bar_shear.update_y_values(max_abs_list(beam.y_bar_shear.y_values, y_bar_shear.y_values))

        for j in range(len(beam.cross_section.horizontal_glue_joints)):
            glue_shears[j].update_y_values(max_abs_list(beam.glue_shears[j].y_values, glue_shears[j].y_values))

        move_loads(1, loads)

    # calculate local buckling stress -> irrelevant to train load
    moment_constraints = []
    beam.cross_section.solve_touch()
    for i in beam.cross_section.matboards:
        # local buckling limit is represented as a moment limit so that all limits could be plotted together
        stress_limit = i.calculate_buckle_strength(beam.cross_section.y_bar)
        # stress = my/i
        # most compressed side is at the top
        y = (i.upper_bound() - beam.cross_section.y_bar)
        if not eq(y, 0, tol = 1e-6):
            m_limit = - stress_limit * beam.cross_section.I / y / 1000
            moment_constraints.append(m_limit)

def annotate_point(ax, point: tuple[float, float], label: str, is_max: bool, dashed_limit: float = None):
    # this function annotates the extrema of a graph with its corresponding FOS
    x, y = point
    color = 'red' if is_max else 'green'
    text = f"{label}: ({x:.1f}, {y:.2f})"
    if dashed_limit is not None and y != 0:
        fos = abs(dashed_limit / y)
        text += f"\nFOS: {fos:.2f}"
    
    ax.plot(x, y, marker='o', color=color, markersize=5, zorder=5)
    xytext = (0, 10) if is_max else (0, -20)
    ax.annotate(text, (x, y), xytext=xytext, textcoords="offset points",
                ha='center', fontsize=8,
                bbox=dict(boxstyle="round,pad=0.2", fc="yellow", alpha=0.6))

def print_simulation_results():
    # this function prints all calculated data

    cs = beam.cross_section
    print("Cross Section Properties")
    print(f" y_bar: {cs.y_bar:.4f} mm")
    print(f" I: {cs.I:.4f} mm^4")
    print(f" Total Area: {cs.total_area:.4f} mm^2")
    q_y_bar = cs.Q_at_height(cs.y_bar)
    print(f" Q at y_bar ({cs.y_bar:.4f} mm): {q_y_bar:.4f} mm^3")
    
    for idx, y_h in enumerate(cs.horizontal_glue_joints):
        q_glue = cs.Q_at_height(y_h)
        print(f" Q at Glue Joint (y={y_h} mm): {q_glue:.4f} mm^3")
    print()

    print("Internal Force & Curvature Extremes")
    v_max_x, v_max_val = shear_max.get_max_point()
    v_min_x, v_min_val = shear_min.get_min_point()
    m_max_x, m_max_val = moment.get_max_point()
    m_min_x, m_min_val = moment.get_min_point()
    phi_min_x, phi_min_val = phi.get_min_point()

    print(f" Max Shear Force: {v_max_val:.4f} kN at x = {v_max_x:.1f} mm")
    print(f" Min Shear Force: {v_min_val:.4f} kN at x = {v_min_x:.1f} mm")
    print(f" Max Bending Moment: {m_max_val:.4f} Nm at x = {m_max_x:.1f} mm")
    print(f" Min Bending Moment: {m_min_val:.4f} Nm at x = {m_min_x:.1f} mm")
    print(f" Min Curvature Phi: {phi_min_val:.6e} at x = {phi_min_x:.1f} mm")
    print()

    print("Stresses & Factors of Safety (FOS)")
    fos_list = []

    top_min_x, top_min_val = top_tensile.get_min_point()
    fos_top_comp = abs(COMPRESSION_LIMIT / top_min_val) if top_min_val != 0 else float('inf')
    fos_list.append(("Top Flange Compression Failure", fos_top_comp))
    print(f" Top Flange Max Compression: {top_min_val:.4f} MPa at x = {top_min_x:.1f} mm | Limit: {COMPRESSION_LIMIT} MPa | FOS: {fos_top_comp:.4f}")

    bot_max_x, bot_max_val = bottom_tensile.get_max_point()
    fos_bot_tens = abs(TENSION_LIMIT / bot_max_val) if bot_max_val != 0 else float('inf')
    fos_list.append(("Bottom Flange Tension Failure", fos_bot_tens))
    print(f" Bottom Flange Max Tension: {bot_max_val:.4f} MPa at x = {bot_max_x:.1f} mm | Limit: {TENSION_LIMIT} MPa | FOS: {fos_bot_tens:.4f}")

    yb_max_x, yb_max_val = y_bar_shear.get_max_point()
    yb_min_x, yb_min_val = y_bar_shear.get_min_point()
    yb_peak = max(abs(yb_max_val), abs(yb_min_val))
    yb_peak_x = yb_max_x if abs(yb_max_val) >= abs(yb_min_val) else yb_min_x
    fos_yb_shear = abs(MATBOARD_SHEAR_LIMIT / yb_peak) if yb_peak != 0 else float('inf')
    fos_list.append(("Matboard Shear Failure at Neutral Axis", fos_yb_shear))
    print(f" Neutral Axis Max Shear Stress: {yb_peak:.4f} MPa at x = {yb_peak_x:.1f} mm | Limit: {MATBOARD_SHEAR_LIMIT} MPa | FOS: {fos_yb_shear:.4f}")

    for idx, g_diag in enumerate(glue_shears):
        y_h = cs.horizontal_glue_joints[idx]
        g_max_x, g_max_val = g_diag.get_max_point()
        g_min_x, g_min_val = g_diag.get_min_point()
        g_peak = max(abs(g_max_val), abs(g_min_val))
        g_peak_x = g_max_x if abs(g_max_val) >= abs(g_min_val) else g_min_x
        fos_glue = abs(GLUE_SHEAR_LIMIT / g_peak) if g_peak != 0 else float('inf')
        fos_list.append((f"Glue Shear Failure (Joint at y={y_h} mm)", fos_glue))
        print(f" Glue Joint (y={y_h} mm) Max Shear Stress: {g_peak:.4f} MPa at x = {g_peak_x:.1f} mm | Limit: {GLUE_SHEAR_LIMIT} MPa | FOS: {fos_glue:.4f}")

    for idx, limit in enumerate(moment_constraints):
        fos_buck = abs(limit / m_min_val) if m_min_val != 0 else float('inf')
        fos_list.append((f"Local Buckling Limit {idx+1}", fos_buck))
        print(f" Local Buckling Moment Limit {idx+1}: {limit:.4f} Nm | Min Moment: {m_min_val:.4f} Nm | FOS: {fos_buck:.4f}")

    print()
    print("Summary & Governing Failure Mode")
    gov_mode, min_fos = min(fos_list, key=lambda item: item[1])
    print(f" Governing Failure Mode: {gov_mode}")
    print(f" Minimum FOS: {min_fos:.4f}")

    total_base_load = lightest_train_weight * 3
    pred_fail_load = total_base_load * min_fos
    print(f" Base Train Load: {total_base_load:.4f} kN ({total_base_load * 1000:.2f} N)")
    print(f" Predicted Failure Load: {pred_fail_load:.4f} kN ({pred_fail_load * 1000:.2f} N)")
    print()


def parse_command(command: str):
    # this function parses the command from the user and calls corresponding functions
    global shear_max, shear_min, moment, phi, top_tensile, bottom_tensile
    global glue_shears, y_bar_shear, moment_constraints
    global lightest_train_weight
    
    tokens = command.strip().split()
    if not tokens:
        return

    cmd = tokens[0].lower()
    args = tokens[1:]

    if cmd == "help":
        print("Command list: ")
        print("  help: show command list")
        print("  add_rect x1 x2 y1 y2: Add rectangle cross section (xmin xmax ymin ymax)")
        print("  clear_rect: clear all cross sections and glue tabs")
        print("  run: run train through and plot graphs")
        print("  change_weight w: change weight of lightest train")
        print("  add_glue y: add a glue joint at height y")

    elif cmd == "change_weight":
        w, = map(float, args)
        lightest_train_weight = w

    elif cmd == "add_glue":
        y, = map(float, args)
        beam.cross_section.add_glue(y)

    elif cmd == "add_rect":
        x1, x2, y1, y2 = map(float, args)
        rect = Rectangle((x1, x2), (y1, y2))
        beam.cross_section.add_rect(rect)

    elif cmd == "clear_rect":
        beam.cross_section.clear_rect()

    elif cmd == "run":
        beam.cross_section.solve()

        shear_max = Diagram(beam.simulation_list)
        shear_min = Diagram(beam.simulation_list)
        moment = Diagram(beam.simulation_list)
        phi = Diagram(beam.simulation_list)
        top_tensile = Diagram(beam.simulation_list)
        bottom_tensile = Diagram(beam.simulation_list)
        y_bar_shear = Diagram(beam.simulation_list)

        run_train()

        print_simulation_results()

        fig1, axs = plt.subplots(4, 1, figsize=(9, 10), sharex=True)

        axs[0].plot(shear_max.x_values, shear_max.y_values, label="Max Shear Force (kN)", color="tab:blue")
        annotate_point(axs[0], shear_max.get_max_point(), "Max Shear", is_max=True)
        axs[0].set_ylabel("Max Shear (kN)")
        axs[0].grid(True)
        axs[0].legend()

        axs[1].plot(shear_min.x_values, shear_min.y_values, label="Min Shear Force (kN)", color="tab:cyan")
        annotate_point(axs[1], shear_min.get_min_point(), "Min Shear", is_max=False)
        axs[1].set_ylabel("Min Shear (kN)")
        axs[1].grid(True)
        axs[1].legend()

        axs[2].plot(moment.x_values, moment.y_values, label="Bending Moment (Nm)", color="tab:orange")
        valid_moment_limits = [i for i in moment_constraints if i <= 0]
        min_moment_limit = min(valid_moment_limits, key=abs) if valid_moment_limits else None
        
        for i in valid_moment_limits:
            axs[2].axhline(y=i, color='red', linestyle='--', linewidth=1.5, label=f"moment limit from local buckling {i:.2f}Nm")
        
        annotate_point(axs[2], moment.get_min_point(), "Min Moment", is_max=False, dashed_limit=min_moment_limit)
        axs[2].set_ylabel("Moment (Nm)")
        axs[2].grid(True)
        axs[2].legend()

        axs[3].plot(phi.x_values, phi.y_values, label="Curvature Phi", color="tab:green")
        annotate_point(axs[3], phi.get_min_point(), "Min Phi", is_max=False)
        axs[3].set_xlabel("Position x (mm)")
        axs[3].set_ylabel("Phi")
        axs[3].grid(True)
        axs[3].legend()

        fig1.suptitle("Beam Simulation Results - Internal Forces")
        fig1.tight_layout()

        fig2, (ax2_1, ax2_2, ax2_3) = plt.subplots(3, 1, figsize=(9, 11), sharex=True)

        ax2_1.plot(top_tensile.x_values, top_tensile.y_values, label="Top Tensile Force", color="tab:purple", linewidth=1.5)
        ax2_1.plot(bottom_tensile.x_values, bottom_tensile.y_values, label="Bottom Tensile Force", color="tab:red", linewidth=1.5)

        ax2_1.axhline(y=TENSION_LIMIT, color='red', linestyle='--', linewidth=1.5, label=f"Tension Limit ({TENSION_LIMIT} MPa)")
        ax2_1.axhline(y=COMPRESSION_LIMIT, color='blue', linestyle='--', linewidth=1.5, label=f"Compression Limit ({COMPRESSION_LIMIT} MPa)")

        annotate_point(ax2_1, top_tensile.get_min_point(), "Top Comp Min", is_max=False, dashed_limit=COMPRESSION_LIMIT)
        annotate_point(ax2_1, bottom_tensile.get_max_point(), "Bottom Tensile Max", is_max=True, dashed_limit=TENSION_LIMIT)

        ax2_1.set_ylabel("Tensile Force / Stress")
        ax2_1.set_title("Beam Tensile Envelope & Material Limits")
        ax2_1.grid(True)
        ax2_1.legend(loc="upper right")

        ax2_2.axhline(y=GLUE_SHEAR_LIMIT, color='darkred', linestyle='--', linewidth=1.5, label=f"Glue Shear Limit ({GLUE_SHEAR_LIMIT} MPa)")
        ax2_2.axhline(y=-GLUE_SHEAR_LIMIT, color='darkred', linestyle='--', linewidth=1.5)

        for idx, glue_diagram in enumerate(glue_shears):
            y_height = beam.cross_section.horizontal_glue_joints[idx]
            ax2_2.plot(glue_diagram.x_values, glue_diagram.y_values, label=f"Glue Joint at y={y_height} mm")
            annotate_point(ax2_2, glue_diagram.get_max_point(), f"Glue y={y_height} Max", is_max=True, dashed_limit=GLUE_SHEAR_LIMIT)
            annotate_point(ax2_2, glue_diagram.get_min_point(), f"Glue y={y_height} Min", is_max=False, dashed_limit=GLUE_SHEAR_LIMIT)

        ax2_2.set_ylabel("Glue Shear Stress (MPa)")
        ax2_2.set_title("Glue Joint Shear Stress Envelope")
        ax2_2.grid(True)
        ax2_2.legend(loc="upper right")

        ax2_3.plot(y_bar_shear.x_values, y_bar_shear.y_values, label="Matboard Shear at y_bar", color="tab:olive", linewidth=1.5)
        ax2_3.axhline(y=MATBOARD_SHEAR_LIMIT, color='brown', linestyle='--', linewidth=1.5, label=f"Matboard Shear Limit ({MATBOARD_SHEAR_LIMIT} MPa)")
        ax2_3.axhline(y=-MATBOARD_SHEAR_LIMIT, color='brown', linestyle='--', linewidth=1.5)

        annotate_point(ax2_3, y_bar_shear.get_max_point(), "Matboard Shear Max", is_max=True, dashed_limit=MATBOARD_SHEAR_LIMIT)
        annotate_point(ax2_3, y_bar_shear.get_min_point(), "Matboard Shear Min", is_max=False, dashed_limit=MATBOARD_SHEAR_LIMIT)

        ax2_3.set_xlabel("Position x (mm)")
        ax2_3.set_ylabel("Matboard Shear Stress (MPa)")
        ax2_3.set_title("Matboard Neutral Axis Shear Stress Envelope")
        ax2_3.grid(True)
        ax2_3.legend(loc="upper right")

        fig2.tight_layout()

        plt.show()

    else:
        print("Unknown command, type 'help' for help")

while True:
    # repeatedly get command from user
    try:
        user_input = input("> ")
        parse_command(user_input)
    except (EOFError, KeyboardInterrupt):
        break
    except Exception as e:
        print(f"error: {e}")