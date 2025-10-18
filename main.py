import json
import os
import platform
import argparse
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation  # Import Decimal for precision

# ---- CONFIGURATION CONSTANTS ----
WRITE_PROTECTION = False  # This global will be updated by args

SPEED_PERCENTAGES = {
    "initial_layer": {"Initial layer": 0.20, "Initial infill": 0.35},
    "walls_perimeters": {"Outer wall": 0.67, "Inner wall": 1.00, "Small perimeters": 0.50, "Vertical shell": 0.80},
    "infill_surfaces": {"Sparse infill": 0.90, "Internal solid infill": 0.83, "Top surface": 0.67},
    "bridges_supports": {"Bridge": 0.17, "Gap infill": 0.83, "Support interface": 0.27},
    "travel": {"travel_speed": 700}  # Default travel speed
}

BAMBU_SPEED_CONFIG_KEYS = {
    "initial_layer": ["initial_layer_speed"],
    "walls_perimeters": ["outer_wall_speed", "inner_wall_speed"],
    "infill_surfaces": ["sparse_infill_speed", "internal_solid_infill_speed", "top_surface_speed"],
    "bridges_supports": ["bridge_speed", "gap_infill_speed", "support_speed", "support_interface_speed"],
    "travel": ["travel_speed"]
}

BLOCKED_VALUES = {
    None,
    "None",
    "nil"
}

FILAMENT_CONFIG_KEYS_FOR_SPEED = ["filament_max_volumetric_speed"]
PROCESS_CONFIG_KEYS_FOR_SPEED = ["line_width", "layer_height"]

PROCESS_FILE_TYPE = "process"
FILAMENT_FILE_TYPE = "filament"

# ---- ARGUMENT PARSER SETUP ----

def build_parser():
    parser = argparse.ArgumentParser(
        description="Modify presets automatically using flags."
    )

    # --write-protection / --wp
    parser.add_argument(
        "--write-protection", "--wp",
        action="store_true",
        help="Stops script from writing to files, allowing only read. May be used without method flag."
    )

    # --method / --mf
    parser.add_argument(
        "--method", "--m",
        choices=[1, 2, 3],
        type=int,
        default=None,
        help="Choose processing method: 1, 2, or 3 (Required in order to use other flags)."
    )

    # --process-file / --process / --pf
    parser.add_argument(
        "--process-file", "--process", "--pf",
        type=str,
        metavar="FILE",
        default=None,
        help="File name for process file to be used."
    )

    # --filament-file / --filament / --ff
    parser.add_argument(
        "--filament-file", "--filament", "--ff",
        type=str,
        metavar="FILE",
        default=None,
        help="File name for filament file to be used."
    )

    # --value / --v
    parser.add_argument(
        "--value", "--v",
        type=str,
        metavar="VALS",
        default=None,
        help=("Comma-separated list of values for the method.")
    )

    # --prompt / --p
    parser.add_argument(
        "--prompt", "--p",
        action="store_true",
        help="Force prompt for confirmation (otherwise auto-confirm changes)."
    )

    return parser

def get_args():
    return build_parser().parse_args()


# ---- HELPER FUNCTIONS ----
def transform_file_arg(arg, ext=False):
    """Ensure the file argument has a .json extension."""
    file_arg = arg.strip()
    if ext and not file_arg.endswith('.json'):
        file_arg += '.json'
    return file_arg

def get_file_from_arg(provided_arg, files_dict, file_type):
    """
    If a file argument is provided, transform it and try to find it in files_dict.
    If not found (or if not provided), fall back to interactive selection.
    """
    if provided_arg is not None:
        key = transform_file_arg(provided_arg, ext=False)
        print("key", key)
        print("files_dict", files_dict)
        if key in files_dict:
            print(f"Automatically selecting {file_type} file: {key}")
            return files_dict[key]
        else:
            print(f"File '{provided_arg}' (transformed to '{key}') not found in {file_type} configs.")
    raise ValueError(f"File '{provided_arg}' not found in {file_type} configs.")

def parse_values(arg_value):
    """
    Parses the --value flag (a comma-separated string).
    Returns a list of Decimal values (or strings where conversion fails).
    """
    if arg_value is None or arg_value.strip() == "":
        return []
    parts = [p.strip() for p in arg_value.split(",")]
    values = []
    for p in parts:
        try:
            values.append(Decimal(p))  # Use Decimal for precision
        except (ValueError, InvalidOperation):  # Handle invalid numeric values
            values.append(p)  # Append the original string if conversion fails
    return values

def calculate_base_speed_from_filament(filament_data, line_width, layer_height):
    """
    Calculate the base print speed using precise Decimal arithmetic.
    """
    max_volumetric_speed = Decimal(filament_data.get("filament_max_volumetric_speed", [0])[0])
    line_width = Decimal(line_width)  # Ensure line_width is a Decimal
    layer_height = Decimal(layer_height)  # Ensure layer_height is a Decimal
    if line_width == 0 or layer_height == 0:
        return 0
    base_speed = max_volumetric_speed / (line_width * layer_height)
    print("bp ", base_speed, "\nbp2", base_speed.to_integral_value(rounding=ROUND_HALF_UP))
    return int(base_speed.to_integral_value(rounding=ROUND_HALF_UP))  # Traditional rounding

def calculate_derived_speeds(base_speed):
    """
    Calculate derived speeds using precise Decimal arithmetic.
    """
    derived_speeds = {}
    base_speed = Decimal(base_speed)  # Ensure base_speed is a Decimal
    for category, speeds in SPEED_PERCENTAGES.items():
        derived_speeds[category] = {}
        for name, value in speeds.items():
            if category == "travel":
                derived_speeds[category][name] = float(Decimal(value))  # Travel speed remains a constant
            elif value is not None:
                derived_speeds[category][name] = float((base_speed * Decimal(value)).quantize(Decimal("0.01")))  # Round to 2 decimal places
            else:
                derived_speeds[category][name] = None
    return derived_speeds

def fetch_config_files(config_path):
    config_files = {}
    if os.path.isdir(config_path):
        for filename in os.listdir(config_path):
            if filename.endswith(".json"):
                name_without_extension = os.path.splitext(filename)[0]
                config_files[name_without_extension] = os.path.join(config_path, filename)
    return config_files

def fetch_all_filament_files(filament_path):
    all_filament_files = fetch_config_files(filament_path)
    base_path = os.path.join(filament_path, "base")
    if os.path.isdir(base_path):
        base_files = fetch_config_files(base_path)
        all_filament_files.update(base_files)
    return all_filament_files

def select_config_file(config_files, file_type=PROCESS_FILE_TYPE):
    if not config_files:
        print(f"No {file_type} files found.")
        return None

    print(f"\nAvailable {file_type} files:")
    keys = list(config_files.keys())
    for i, name in enumerate(keys):
        print(f"{i + 1}. {name}")

    while True:
        selection = input(f"Enter the number of the {file_type} file to use (or 'q' to quit): ").lower()
        if selection == "q":
            return None
        try:
            index = int(selection) - 1
            if 0 <= index < len(keys):
                selected_name = keys[index]
                return config_files[selected_name]
            else:
                print("Invalid selection. Please enter a number from the list.")
        except ValueError:
            print("Invalid input. Please enter a number or 'q'.")

def load_config_file(file_path):
    try:
        with open(file_path, "r") as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"Error: File not found at '{file_path}'.")
        return None
    except json.JSONDecodeError:
        print(f"Error: Could not decode JSON from '{file_path}'.")
        return None
    except Exception as e:
        print(f"An error occurred while reading '{file_path}': {e}")
        return None

def get_inherited_value(current_data, key, all_configs, current_path, user_config_path, system_config_path, file_type, checked_files=None, searched_system_already=False):
    if checked_files is None:
        checked_files = set()

    if current_path in checked_files:
        return None
    checked_files.add(current_path)

    if key in current_data:
        value = current_data[key]
        if isinstance(value, list) and len(value) > 0:
            # Extract the first value from the list and convert to the appropriate type
            try:
                return float(value[0])  # Convert to float if possible
            except ValueError:
                return value[0]  # Return as-is if conversion fails
        elif value not in BLOCKED_VALUES:
            return value
    if "inherits" in current_data and current_data["inherits"]:
        inherited_name = current_data["inherits"]
        inherited_base_name = transform_file_arg(inherited_name, ext=True) # Use the same transformation as file arg parsing

        # Construct paths for user and system directories
        user_inherited_path = os.path.join(user_config_path, inherited_name)
        system_inherited_path = os.path.join(system_config_path, inherited_name)

        # Search in user config directory first if not already searched system or started from system
        if not searched_system_already:
            if inherited_base_name in all_configs:
                inherited_path = all_configs[inherited_base_name]
                inherited_data = load_config_file(inherited_path)
                if inherited_data:
                    result = get_inherited_value(inherited_data, key, all_configs, inherited_path, user_config_path, system_config_path, file_type, checked_files)
                    if result is not None:
                        return result
            elif os.path.exists(user_inherited_path): # Check if file exists even if not in all_configs (for files not in the current user dir listing but might be there)
                inherited_data = load_config_file(user_inherited_path)
                if inherited_data:
                    result = get_inherited_value(inherited_data, key, all_configs, user_inherited_path, user_config_path, system_config_path, file_type, checked_files)
                    if result is not None:
                        return result

        # If not found in user config, or if we've already searched user config and now proceeding to system, search system config
        if os.path.exists(system_inherited_path):
            system_inherited_data = load_config_file(system_inherited_path)
            if system_inherited_data:
                # Important: set searched_system_already to True to prevent going back to user config from system inheritance chain
                result = get_inherited_value(system_inherited_data, key, {}, system_inherited_path, user_config_path, system_config_path, file_type, checked_files, searched_system_already=True)
                if result is not None:
                    return result
        else:
            raise ValueError(f"Inherited file '{inherited_name}' not found in user directory '{user_config_path}' or system directory '{system_config_path}' while searching for '{key}' in '{current_path}'.")
    else:
        raise ValueError(f"Value '{key}' not found and no inheritance defined in '{current_path}'.")
    return None

def save_config_with_confirmation(file_path, config_data, changes, description, auto_confirm=True):
    """
    Save configuration changes with optional confirmation.
    If auto_confirm is True, changes are saved without user interaction.
    """
    # Filter out changes that are already present in the file
    new_changes = {}
    for key, value in changes.items():
        # Check if the key is a speed setting and format it correctly
        for category, keys in BAMBU_SPEED_CONFIG_KEYS.items():
            if key in keys:
                new_changes[key] = [str(value)]  # Save as a list containing a string
                break
        else:
            # If not a speed setting, save as-is
            new_changes[key] = value

    if not new_changes:
        print(f"No changes to save for {description}. All values are already up-to-date.")
        return False

    if auto_confirm:
        config_data.update(new_changes)
        if not WRITE_PROTECTION:
            try:
                with open(file_path, "w") as f:
                    json.dump(config_data, f, indent=4)
                print(f"Successfully wrote changes to: {os.path.basename(file_path)}")
                return True
            except Exception as e:
                print(f"Error writing to '{os.path.basename(file_path)}': {e}")
                return False
        else:
            print("Write protection is enabled. Changes were not saved.")
            return False
    else:
        print(f"\nProposed changes to {description}:")
        for key, value in new_changes.items():
            print(f"- {key}: {value} (current: {config_data.get(key)})")
        save_changes = input(f"\nDo you want to save these changes to {os.path.basename(file_path)}? (y/N): ").lower()
        if save_changes == "y":
            config_data.update(new_changes)
            if not WRITE_PROTECTION:
                try:
                    with open(file_path, "w") as f:
                        json.dump(config_data, f, indent=4)
                    print(f"Successfully wrote changes to: {os.path.basename(file_path)}")
                    return True
                except Exception as e:
                    print(f"Error writing to '{os.path.basename(file_path)}': {e}")
                    return False
            else:
                print("Write protection is enabled. Changes were not saved.")
                return False
        else:
            print(f"Changes to {os.path.basename(file_path)} not saved.")
            return False

# ---- MAIN FUNCTIONS ----

def calculate_and_apply_speeds(process_config_files, filament_config_files, auto_prompt_flag=False, auto_mode=False):
    user_process_config_path = os.path.join(base_config_path, PROCESS_FILE_TYPE)
    system_process_config_path = os.path.join(base_system_config_base_path, PROCESS_FILE_TYPE)
    selected_process_file_path = select_config_file(process_config_files, PROCESS_FILE_TYPE) if not auto_mode else get_file_from_arg(args.process_file, process_config_files, PROCESS_FILE_TYPE)
    
    if not selected_process_file_path:
        return
    process_config_data = load_config_file(selected_process_file_path)
    if not process_config_data:
        return
    selected_filament_file_path = select_config_file(filament_config_files, FILAMENT_FILE_TYPE) if not auto_mode else get_file_from_arg(args.filament_file, filament_config_files, FILAMENT_FILE_TYPE)
    if not selected_filament_file_path:
        return
    filament_config_data = load_config_file(selected_filament_file_path)
    if not filament_config_data:
        return

    travel_speed_str = get_inherited_value(
        process_config_data, "travel_speed", process_config_files, selected_process_file_path, user_process_config_path, system_process_config_path, PROCESS_FILE_TYPE
    )

    if travel_speed_str is not None:
        SPEED_PERCENTAGES["travel"]["travel_speed"] = float(travel_speed_str[0]) if isinstance(travel_speed_str, list) else float(travel_speed_str)
        process_config_data["travel_speed"] = SPEED_PERCENTAGES["travel"]["travel_speed"]

    line_width_str = get_inherited_value(
        process_config_data, "line_width", process_config_files, selected_process_file_path, user_process_config_path, system_process_config_path, PROCESS_FILE_TYPE
    )
    layer_height_str = get_inherited_value(
        process_config_data, "layer_height", process_config_files, selected_process_file_path, user_process_config_path, system_process_config_path, PROCESS_FILE_TYPE
    )

    line_width = float(line_width_str)
    layer_height = float(layer_height_str)
    base_speed = calculate_base_speed_from_filament(filament_config_data, line_width, layer_height)
    derived_speeds = calculate_derived_speeds(base_speed)

    if auto_mode:
        try:
            if not line_width_str or not layer_height_str:
                raise ValueError("Missing required values for line width or layer height.")

            # Check for additional value in --v for travel speed
            if value_list:
                try:
                    travel_speed_override = int(value_list.pop(0))
                    derived_speeds["travel"]["travel_speed"] = travel_speed_override
                except ValueError:
                    pass # Keep the current travel speed if conversion fails

        except ValueError as e:
            raise ValueError(f"Error while fetching configuration values: {e}")
    else:
        try:
            manual_travel_speed_str = input(f"\nSet Travel Speed (current: {SPEED_PERCENTAGES['travel']['travel_speed']} mm/s, press Enter to keep): ")
            if manual_travel_speed_str != "":
                try:
                    derived_speeds["travel"]["travel_speed"] = int(manual_travel_speed_str)
                except ValueError:
                    print("Invalid travel speed entered, keeping default.")
        except ValueError as e:
            print(f"Error: {e}")

    changes_to_save = {}
    for category, speeds in derived_speeds.items():
        for speed_name, speed_value in speeds.items():
            key = speed_name.lower().replace(" ", "_")
            changes_to_save[key] = speed_value
            
    save_config_with_confirmation(selected_process_file_path, process_config_data, changes_to_save,
                                  "process profile (speed settings)",
                                  auto_confirm=(not auto_prompt_flag if auto_mode else False))

def calibrate_nozzle_temperature(filament_config_files, auto_prompt_flag=False, value_list=None, auto_mode=False):
    user_filament_config_path = os.path.join(base_config_path, FILAMENT_FILE_TYPE)
    system_filament_config_path = os.path.join(base_system_config_base_path, FILAMENT_FILE_TYPE)

    selected_filament_file_path = select_config_file(filament_config_files, FILAMENT_FILE_TYPE) if not auto_mode else get_file_from_arg(args.filament_file, filament_config_files, FILAMENT_FILE_TYPE)
    if not selected_filament_file_path:
        return
    filament_config_data = load_config_file(selected_filament_file_path)
    if not filament_config_data:
        return

    if auto_mode:
        try:
            if not value_list:
                raise ValueError("Missing required value for nozzle temperature calibration.")
            best_temp = round(float(value_list.pop(0)), 2)

            proposed_changes = {
                "nozzle_temperature": best_temp,
                "nozzle_temperature_range_low": round(best_temp - 30, 2),
                "nozzle_temperature_range_high": round(best_temp + 10, 2),
            }
            default_initial_temp = filament_config_data.get("nozzle_temperature_initial_layer")
            if default_initial_temp is None:
                proposed_changes["nozzle_temperature_initial_layer"] = best_temp
            elif value_list:
                proposed_changes["nozzle_temperature_initial_layer"] = round(float(value_list.pop(0)), 2)
            else:
                proposed_changes["nozzle_temperature_initial_layer"] = default_initial_temp
        except ValueError as e:
            raise(f"Error: {e}")
    else:
        try:
            best_temp = round(float(input("Enter the nozzle temperature at which the test print looked best: ")), 2)
            proposed_changes = {
                "nozzle_temperature": best_temp,
                "nozzle_temperature_range_low": round(best_temp - 30, 2),
                "nozzle_temperature_range_high": round(best_temp + 10, 2),
            }
            default_initial_temp = get_inherited_value(
                filament_config_data, "nozzle_temperature_initial_layer", filament_config_files, selected_filament_file_path, user_filament_config_path, system_filament_config_path, FILAMENT_FILE_TYPE
            )
            if default_initial_temp is None:
                proposed_changes["nozzle_temperature_initial_layer"] = best_temp
            else:
                change_initial_temp = input(f"Enter a different initial layer temperature (or 'k' to keep {default_initial_temp}): ").lower()
                if change_initial_temp != "k":
                    try:
                        initial_temp = float(change_initial_temp)
                        proposed_changes["nozzle_temperature_initial_layer"] = initial_temp
                    except ValueError:
                        proposed_changes["nozzle_temperature_initial_layer"] = default_initial_temp
                else:
                    proposed_changes["nozzle_temperature_initial_layer"] = default_initial_temp
        except ValueError:
            print("Invalid input. Please enter a valid number.")
    
    save_config_with_confirmation(selected_filament_file_path, filament_config_data, proposed_changes,
                                  "filament profile (nozzle temperatures)",
                                  auto_confirm=(auto_prompt_flag))

def calibrate_retraction_distance(filament_config_files, auto_prompt_flag=False, value_list=None, auto_mode=False):
    selected_filament_file_path = select_config_file(filament_config_files, FILAMENT_FILE_TYPE) if not auto_mode else get_file_from_arg(args.filament_file, filament_config_files, FILAMENT_FILE_TYPE)

    if not selected_filament_file_path:
        return
    filament_config_data = load_config_file(selected_filament_file_path)
    if not filament_config_data:
        return

    user_filament_config_path = os.path.join(base_config_path, FILAMENT_FILE_TYPE)
    system_filament_config_path = os.path.join(base_system_config_base_path, FILAMENT_FILE_TYPE)

    if auto_mode:
        try:
            if len(value_list) < 3:
                raise ValueError("Missing required values for retraction distance calibration.")
            start_distance = round(float(value_list.pop(0)), 2)
            step_size = round(float(value_list.pop(0)), 2)
            ok_rings = int(value_list.pop(0))
            calculated_retraction = round(start_distance + (ok_rings - 1) * step_size, 2)

            proposed_changes = {"filament_retraction_length": calculated_retraction}
            if value_list:
                proposed_changes["filament_retraction_speed"] = round(float(value_list.pop(0)), 2)
        except ValueError as e:
            raise ValueError(f"Error: {e}")
    else:
        try:
            start_distance = round(float(input("Enter the starting retraction distance (e.g., 0.8): ")), 2)
            step_size = round(float(input("Enter the step size between rings (e.g., 0.2): ")), 2)
            ok_rings = int(input("Enter the number of the last ring (starting at 1) that was not stringy: "))

            calculated_retraction = round(start_distance + (ok_rings - 1) * step_size, 2)

            proposed_changes = {"filament_retraction_length": calculated_retraction}

            try:
                default_retract_speed = get_inherited_value(
                    filament_config_data, "filament_retraction_speed", filament_config_files, selected_filament_file_path, user_filament_config_path, system_filament_config_path, FILAMENT_FILE_TYPE
                )
            except ValueError:
                default_retract_speed = None

            default_retract_speed_str = str(default_retract_speed) if default_retract_speed is not None else "not set in profile"
            change_retract_speed = input(f"Enter new Retraction Speed (current: {default_retract_speed_str}) or 'k' to keep: ").lower()
            if change_retract_speed != "k":
                try:
                    retract_speed = round(float(change_retract_speed), 2)
                    proposed_changes["filament_retraction_speed"] = retract_speed
                except ValueError:
                    print("Invalid retraction speed entered, keeping default.")
        except ValueError:
            print("Invalid input. Please enter numeric values.")

    save_config_with_confirmation(selected_filament_file_path, filament_config_data, proposed_changes,
                                      "filament profile (retraction settings)",
                                      auto_confirm=(not auto_prompt_flag if auto_mode else False))

def main_menu(process_config_files, filament_config_files, base_config_path):
    while True:
        print("""\n
What would you like to do?
1. Calculate and apply speed settings to a process profile.
2. Calibrate and update nozzle temperatures in a filament profile.
3. Calibrate and update retraction distance in a filament profile.
q. Quit""")
        action = input("Enter your choice (1, 2, 3, or q): ").lower()
        if action == "1":
            calculate_and_apply_speeds(process_config_files=process_config_files, filament_config_files=filament_config_files)
        elif action == "2":
            calibrate_nozzle_temperature(filament_config_files=filament_config_files)
        elif action == "3":
            calibrate_retraction_distance(filament_config_files=filament_config_files)
        elif action == "q":
            print("Exiting.")
            break
        else:
            print("Invalid choice. Please enter 1, 2, 3, or q.")

def get_user_config_base_path():
    if platform.system() == "Windows":
        user_home = os.environ.get("USERPROFILE", "")
        user_config_base_path = os.path.join(user_home, "AppData", "Roaming", "BambuStudio", "user")
    else:
        user_home = os.path.expanduser("~")
        user_config_base_path = os.path.join(user_home, ".config", "BambuStudio", "user")
    if not os.path.exists(user_config_base_path):
        print(f"Configuration directory not found: {user_config_base_path}")
        return None
    return user_config_base_path

def get_system_config_base_path():
    if platform.system() == "Windows":
        user_home = os.environ.get("USERPROFILE", "")
        user_config_base_path = os.path.join(user_home, "AppData", "Roaming", "BambuStudio", "system", "BBL")
    else:
        user_home = os.path.expanduser("~")
        user_config_base_path = os.path.join(user_home, ".config", "BambuStudio", "system", "BBL")
    if not os.path.exists(user_config_base_path):
        print(f"Configuration directory not found: {user_config_base_path}")
        return None
    return user_config_base_path

def select_user_directory(user_config_base_path):
    user_directories = [d for d in os.listdir(user_config_base_path)
                        if os.path.isdir(os.path.join(user_config_base_path, d)) and d != "default"]
    if not user_directories:
        print("No user-specific configuration directory found (other than 'default').")
        return None
    elif len(user_directories) > 1:
        print("Multiple user configuration directories found. Please select one:")
        for i, dirname in enumerate(user_directories):
            print(f"{i + 1}. {dirname}")
        while True:
            try:
                selection = int(input("Enter the number of your user directory: ")) - 1
                if 0 <= selection < len(user_directories):
                    return os.path.join(user_config_base_path, user_directories[selection])
                else:
                    print("Invalid selection.")
            except ValueError:
                print("Invalid input. Please enter a number.")
    else:
        return os.path.join(user_config_base_path, user_directories[0])

# ---- MAIN PROGRAM FLOW ----
if __name__ == "__main__":
    try:
        args = get_args()
        # Set WRITE_PROTECTION global per argument
        WRITE_PROTECTION = args.write_protection

        # Determine auto mode flags
        auto_prompt_flag = args.prompt  # If True, force interactive confirmation

        user_config_base_path = get_user_config_base_path()
        if not user_config_base_path:
            exit()

        base_config_path = select_user_directory(user_config_base_path)
        if not base_config_path:
            exit()
        print(f"Using configuration directory: {base_config_path}")

        base_system_config_base_path = get_system_config_base_path()
        if not base_system_config_base_path:
            exit()
        print(f"Using system configuration directory: {base_system_config_base_path}")

        process_config_path = os.path.join(base_config_path, PROCESS_FILE_TYPE)
        filament_config_path = os.path.join(base_config_path, FILAMENT_FILE_TYPE)

        process_config_files = fetch_config_files(process_config_path)
        filament_config_files = fetch_all_filament_files(filament_config_path)

        if not process_config_files:
            print("No process config files found. Please add one in Bambu Studio.")
            exit()
        if not filament_config_files:
            print("No filament config files found. Please add one in Bambu Studio.")
            exit()

        # Parse the --value flag (if any)
        value_list = parse_values(args.value)

        # If any command-line arguments were provided (i.e. auto mode),
        # we assume the user wants the automatic workflow.
        if args.method in [1, 2, 3]:
            method = args.method
            if method == 1:
                calculate_and_apply_speeds(process_config_files=process_config_files, filament_config_files=filament_config_files, auto_prompt_flag=auto_prompt_flag, auto_mode=True)
            elif method == 2:
                calibrate_nozzle_temperature(filament_config_files=filament_config_files, auto_prompt_flag=auto_prompt_flag, value_list=value_list, auto_mode=True)
            elif method == 3:
                calibrate_retraction_distance(filament_config_files=filament_config_files, auto_prompt_flag=auto_prompt_flag, value_list=value_list, auto_mode=True)
            else:
                print("Invalid method specified.")
        else:
            main_menu(process_config_files, filament_config_files, base_config_path)

    except KeyboardInterrupt:
        print("\nProgram interrupted by user. Exiting...")