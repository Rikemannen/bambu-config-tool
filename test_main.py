import unittest
from unittest.mock import patch, mock_open, MagicMock, call
import json
import os
import tempfile
import shutil
from decimal import Decimal, ROUND_HALF_UP
import argparse
import main

class TestConfigModifier(unittest.TestCase):

    def setUp(self):
        """Set up test environment, like creating temporary directories."""
        self.test_dir = tempfile.mkdtemp()
        self.user_dir = os.path.join(self.test_dir, "user", "1234567890")
        self.system_dir = os.path.join(self.test_dir, "system", "BBL")
        self.process_path = os.path.join(self.user_dir, main.PROCESS_FILE_TYPE)
        self.filament_path = os.path.join(self.user_dir, main.FILAMENT_FILE_TYPE)
        self.filament_base_path = os.path.join(self.filament_path, "base")
        self.system_process_path = os.path.join(self.system_dir, main.PROCESS_FILE_TYPE)
        self.system_filament_path = os.path.join(self.system_dir, main.FILAMENT_FILE_TYPE)

        os.makedirs(self.process_path, exist_ok=True)
        os.makedirs(self.filament_path, exist_ok=True)
        os.makedirs(self.filament_base_path, exist_ok=True)
        os.makedirs(self.system_process_path, exist_ok=True)
        os.makedirs(self.system_filament_path, exist_ok=True)

        # Set global config paths used within functions (mocking where they are usually set)
        main.base_config_path = self.user_dir
        main.base_system_config_base_path = self.system_dir

        # Reset global WRITE_PROTECTION before each test
        main.WRITE_PROTECTION = False

    def tearDown(self):
        """Clean up temporary directories after tests."""
        shutil.rmtree(self.test_dir)
        # Reset global WRITE_PROTECTION after each test
        main.WRITE_PROTECTION = False

    # ---- Test Argument Parser ----
    def test_build_parser(self):
        parser = main.build_parser()
        self.assertIsInstance(parser, argparse.ArgumentParser)
        # Check a few key arguments
        args = parser.parse_args(['--wp', '--m', '1', '--pf', 'test.json', '--ff', 'fila.json', '-v', '100', '-p'])
        self.assertTrue(args.write_protection)
        self.assertEqual(args.method, 1)
        self.assertEqual(args.process_file, 'test.json')
        self.assertEqual(args.filament_file, 'fila.json')
        self.assertEqual(args.value, '100')
        self.assertTrue(args.prompt)

    # ---- Test Helper Functions ----
    def test_transform_file_arg(self):
        self.assertEqual(main.transform_file_arg("test"), "test.json")
        self.assertEqual(main.transform_file_arg("test.json"), "test.json")
        self.assertEqual(main.transform_file_arg("  test  "), "test.json")
        self.assertEqual(main.transform_file_arg("  test.json  "), "test.json")

    def test_get_file_from_arg_found(self):
        files_dict = {"test.json": "/path/to/test.json"}
        result = main.get_file_from_arg("test", files_dict, "process")
        self.assertEqual(result, "/path/to/test.json")
        result = main.get_file_from_arg("test.json", files_dict, "process")
        self.assertEqual(result, "/path/to/test.json")

    def test_get_file_from_arg_not_found(self):
        files_dict = {"another.json": "/path/to/another.json"}
        with self.assertRaisesRegex(ValueError, "File 'test' not found"):
            main.get_file_from_arg("test", files_dict, "process")
        with self.assertRaisesRegex(ValueError, "File 'test.json' not found"):
            main.get_file_from_arg("test.json", files_dict, "process")

    def test_get_file_from_arg_none_provided(self):
        files_dict = {"test.json": "/path/to/test.json"}
        # This function expects a provided arg, testing None explicitly
        with self.assertRaisesRegex(ValueError, "File 'None' not found"):
             main.get_file_from_arg(None, files_dict, "process")

    def test_parse_values(self):
        self.assertEqual(main.parse_values(None), [])
        self.assertEqual(main.parse_values(""), [])
        self.assertEqual(main.parse_values("  "), [])
        self.assertEqual(main.parse_values("100"), [Decimal("100")])
        self.assertEqual(main.parse_values("100, 20.5 , abc , 30"),
                         [Decimal("100"), Decimal("20.5"), "abc", Decimal("30")])
        self.assertEqual(main.parse_values("invalid"), ["invalid"])

    def test_calculate_base_speed_from_filament(self):
        filament_data = {"filament_max_volumetric_speed": ["12"]}
        lw = Decimal("0.4")
        lh = Decimal("0.2")
        expected_speed = int(Decimal("12") / (lw * lh)) # 12 / 0.08 = 150
        self.assertEqual(main.calculate_base_speed_from_filament(filament_data, lw, lh), expected_speed)

        # Test missing key - should default to 0
        filament_data_missing = {}
        self.assertEqual(main.calculate_base_speed_from_filament(filament_data_missing, lw, lh), 0)

        # Test zero dimension
        self.assertEqual(main.calculate_base_speed_from_filament(filament_data, 0, lh), 0)
        self.assertEqual(main.calculate_base_speed_from_filament(filament_data, lw, 0), 0)

        # Test with non-list value (should still work if it's a single value)
        filament_data_single = {"filament_max_volumetric_speed": "15"}
        expected_speed_single = int(Decimal("15") / (lw * lh)) # 15 / 0.08 = 187.5 -> 188
        # self.assertEqual(main.calculate_base_speed_from_filament(filament_data_single, lw, lh), expected_speed_single)
        # Correction: The original code expects a list `[0]`, so a direct string will cause an error.
        # Let's test the expected list behavior.
        filament_data_list = {"filament_max_volumetric_speed": ["15"]}
        expected_speed_list = int(Decimal("15") / (lw * lh)) # 15 / 0.08 = 187.5 -> 188
        self.assertEqual(main.calculate_base_speed_from_filament(filament_data_list, lw, lh), expected_speed_list)


    def test_calculate_derived_speeds(self):
        base_speed = 100
        derived = main.calculate_derived_speeds(base_speed)

        # Check a few values based on SPEED_PERCENTAGES
        self.assertAlmostEqual(derived["initial_layer"]["Initial layer"], 100 * 0.20)
        self.assertAlmostEqual(derived["walls_perimeters"]["Inner wall"], 100 * 1.00)
        self.assertAlmostEqual(derived["infill_surfaces"]["Top surface"], 100 * 0.67)
        self.assertEqual(derived["travel"]["travel_speed"], main.SPEED_PERCENTAGES["travel"]["travel_speed"]) # Should use the default travel speed

        # Test with different base speed
        base_speed_2 = 200
        derived_2 = main.calculate_derived_speeds(base_speed_2)
        self.assertAlmostEqual(derived_2["walls_perimeters"]["Outer wall"], 200 * 0.67)
        self.assertEqual(derived_2["travel"]["travel_speed"], main.SPEED_PERCENTAGES["travel"]["travel_speed"])


    def test_fetch_config_files(self):
        # Create dummy files
        with open(os.path.join(self.process_path, "config1.json"), "w") as f: f.write("{}")
        with open(os.path.join(self.process_path, "config2.json"), "w") as f: f.write("{}")
        with open(os.path.join(self.process_path, "not_json.txt"), "w") as f: f.write("hello")

        files = main.fetch_config_files(self.process_path)
        self.assertEqual(len(files), 2)
        self.assertIn("config1", files)
        self.assertIn("config2", files)
        self.assertEqual(files["config1"], os.path.join(self.process_path, "config1.json"))

        # Test non-existent path
        files_non_existent = main.fetch_config_files(os.path.join(self.test_dir, "nonexistent"))
        self.assertEqual(files_non_existent, {})

    def test_fetch_all_filament_files(self):
         # Create dummy files
        with open(os.path.join(self.filament_path, "fila1.json"), "w") as f: f.write("{}")
        with open(os.path.join(self.filament_base_path, "base_fila.json"), "w") as f: f.write("{}")
        with open(os.path.join(self.filament_path, "not_json.txt"), "w") as f: f.write("hello")

        files = main.fetch_all_filament_files(self.filament_path)
        self.assertEqual(len(files), 2)
        self.assertIn("fila1", files)
        self.assertIn("base_fila", files)
        self.assertEqual(files["fila1"], os.path.join(self.filament_path, "fila1.json"))
        self.assertEqual(files["base_fila"], os.path.join(self.filament_base_path, "base_fila.json"))

    @patch('builtins.input', side_effect=['1', 'q']) # Simulate choosing 1st, then 'q'
    def test_select_config_file_valid_then_quit(self, mock_input):
        config_files = {"config1": "/path/1", "config2": "/path/2"}
        # First call selects '1'
        selected = main.select_config_file(config_files, "test")
        self.assertEqual(selected, "/path/1")
        # Second call selects 'q'
        selected_quit = main.select_config_file(config_files, "test")
        self.assertIsNone(selected_quit)
        self.assertEqual(mock_input.call_count, 2)

    @patch('builtins.input', side_effect=['invalid', '3', '1']) # Simulate invalid, out of bounds, then valid
    def test_select_config_file_invalid_input(self, mock_input):
        config_files = {"config1": "/path/1", "config2": "/path/2"}
        selected = main.select_config_file(config_files, "test")
        self.assertEqual(selected, "/path/1")
        self.assertEqual(mock_input.call_count, 3)

    def test_select_config_file_no_files(self):
         selected = main.select_config_file({}, "test")
         self.assertIsNone(selected)

    def test_load_config_file_success(self):
        file_path = os.path.join(self.test_dir, "valid.json")
        data = {"key": "value", "number": 123}
        with open(file_path, "w") as f:
            json.dump(data, f)
        loaded_data = main.load_config_file(file_path)
        self.assertEqual(loaded_data, data)

    def test_load_config_file_not_found(self):
        loaded_data = main.load_config_file(os.path.join(self.test_dir, "nonexistent.json"))
        self.assertIsNone(loaded_data)

    def test_load_config_file_invalid_json(self):
        file_path = os.path.join(self.test_dir, "invalid.json")
        with open(file_path, "w") as f:
            f.write("{ key: value }") # Invalid JSON
        loaded_data = main.load_config_file(file_path)
        self.assertIsNone(loaded_data)

    # ---- Test get_inherited_value (Complex) ----
    def _create_config_file(self, path, name, data):
        filepath = os.path.join(path, name + ".json")
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, "w") as f:
            json.dump(data, f)
        return filepath

    def test_get_inherited_value_direct_hit(self):
        file_path = self._create_config_file(self.process_path, "direct", {"my_key": "direct_value", "inherits": "base"})
        data = main.load_config_file(file_path)
        all_configs = {"direct": file_path}
        value = main.get_inherited_value(data, "my_key", all_configs, file_path, self.process_path, self.system_process_path, "process")
        self.assertEqual(value, "direct_value")

    def test_get_inherited_value_user_inheritance(self):
        base_path = self._create_config_file(self.process_path, "base", {"my_key": "base_value"})
        user_path = self._create_config_file(self.process_path, "user", {"inherits": "base", "other_key": "user_specific"})
        user_data = main.load_config_file(user_path)
        all_configs = {"user": user_path, "base": base_path} # Must include inherited file if in same dir

        value = main.get_inherited_value(user_data, "my_key", all_configs, user_path, self.process_path, self.system_process_path, "process")
        self.assertEqual(value, "base_value")
        other_value = main.get_inherited_value(user_data, "other_key", all_configs, user_path, self.process_path, self.system_process_path, "process")
        self.assertEqual(other_value, "user_specific")

    def test_get_inherited_value_system_inheritance(self):
        system_base_path = self._create_config_file(self.system_process_path, "system_base", {"my_key": "system_base_value"})
        user_path = self._create_config_file(self.process_path, "user_inherits_system", {"inherits": "system_base", "other_key": "user_value"})
        user_data = main.load_config_file(user_path)
        all_user_configs = {"user_inherits_system": user_path} # System base is NOT in user list

        value = main.get_inherited_value(user_data, "my_key", all_user_configs, user_path, self.process_path, self.system_process_path, "process")
        self.assertEqual(value, "system_base_value")

    def test_get_inherited_value_multi_level_inheritance(self):
        system_base_path = self._create_config_file(self.system_process_path, "sys_base", {"level3_key": "sys_base_val"})
        user_mid_path = self._create_config_file(self.process_path, "user_mid", {"inherits": "sys_base", "level2_key": "user_mid_val"})
        user_top_path = self._create_config_file(self.process_path, "user_top", {"inherits": "user_mid", "level1_key": "user_top_val"})
        user_top_data = main.load_config_file(user_top_path)
        all_user_configs = {"user_top": user_top_path, "user_mid": user_mid_path}

        val1 = main.get_inherited_value(user_top_data, "level1_key", all_user_configs, user_top_path, self.process_path, self.system_process_path, "process")
        val2 = main.get_inherited_value(user_top_data, "level2_key", all_user_configs, user_top_path, self.process_path, self.system_process_path, "process")
        val3 = main.get_inherited_value(user_top_data, "level3_key", all_user_configs, user_top_path, self.process_path, self.system_process_path, "process")

        self.assertEqual(val1, "user_top_val")
        self.assertEqual(val2, "user_mid_val")
        self.assertEqual(val3, "sys_base_val")

    def test_get_inherited_value_blocked_value(self):
        base_path = self._create_config_file(self.process_path, "base_blocked", {"my_key": "base_value"})
        user_path = self._create_config_file(self.process_path, "user_blocked", {"inherits": "base_blocked", "my_key": "None"}) # Blocked value
        user_data = main.load_config_file(user_path)
        all_configs = {"user_blocked": user_path, "base_blocked": base_path}

        # Should skip the blocked value and get the base value
        value = main.get_inherited_value(user_data, "my_key", all_configs, user_path, self.process_path, self.system_process_path, "process")
        self.assertEqual(value, "base_value")

    def test_get_inherited_value_list_value(self):
        file_path = self._create_config_file(self.process_path, "list_val", {"my_list_key": ["a", "b"]})
        data = main.load_config_file(file_path)
        all_configs = {"list_val": file_path}
        value = main.get_inherited_value(data, "my_list_key", all_configs, file_path, self.process_path, self.system_process_path, "process")
        self.assertEqual(value, ["a", "b"])


    def test_get_inherited_value_not_found_no_inheritance(self):
        file_path = self._create_config_file(self.process_path, "no_inherit", {"other_key": "value"})
        data = main.load_config_file(file_path)
        all_configs = {"no_inherit": file_path}
        with self.assertRaisesRegex(ValueError, "Value 'missing_key' not found and no inheritance defined"):
            main.get_inherited_value(data, "missing_key", all_configs, file_path, self.process_path, self.system_process_path, "process")

    def test_get_inherited_value_not_found_with_inheritance(self):
        base_path = self._create_config_file(self.process_path, "base_missing", {"another_key": "base_value"})
        user_path = self._create_config_file(self.process_path, "user_missing", {"inherits": "base_missing", "other_key": "user_specific"})
        user_data = main.load_config_file(user_path)
        all_configs = {"user_missing": user_path, "base_missing": base_path}
        # The error message might vary depending on where it fails, but it should fail
        with self.assertRaises(ValueError): # Check for any ValueError
             main.get_inherited_value(user_data, "key_does_not_exist", all_configs, user_path, self.process_path, self.system_process_path, "process")


    def test_get_inherited_value_inheritance_file_not_found(self):
        user_path = self._create_config_file(self.process_path, "user_bad_inherit", {"inherits": "non_existent_base", "key": "v"})
        user_data = main.load_config_file(user_path)
        all_configs = {"user_bad_inherit": user_path}
        with self.assertRaisesRegex(ValueError, "Inherited file 'non_existent_base' not found"):
            main.get_inherited_value(user_data, "key", all_configs, user_path, self.process_path, self.system_process_path, "process")

    # ---- Test save_config_with_confirmation ----
    @patch('builtins.open', new_callable=mock_open)
    @patch('json.dump')
    def test_save_config_auto_confirm_changes(self, mock_dump, mock_file):
        file_path = "/fake/path/config.json"
        config_data = {"key1": "old", "key2": "same"}
        changes = {"key1": "new", "key2": "same", "key3": "added"}
        main.WRITE_PROTECTION = False

        result = main.save_config_with_confirmation(file_path, config_data, changes, "Test Desc", auto_confirm=True)

        self.assertTrue(result)
        mock_file.assert_called_once_with(file_path, "w")
        expected_saved_data = {"key1": "new", "key2": "same", "key3": "added"}
        mock_dump.assert_called_once_with(expected_saved_data, mock_file(), indent=4)
        self.assertEqual(config_data, expected_saved_data) # Check original dict was updated

    @patch('builtins.open', new_callable=mock_open)
    @patch('json.dump')
    def test_save_config_auto_confirm_no_changes(self, mock_dump, mock_file):
        file_path = "/fake/path/config.json"
        config_data = {"key1": "val1", "key2": "val2"}
        changes = {"key1": "val1"} # Only existing value
        main.WRITE_PROTECTION = False

        result = main.save_config_with_confirmation(file_path, config_data, changes, "Test Desc", auto_confirm=True)

        self.assertFalse(result)
        mock_file.assert_not_called()
        mock_dump.assert_not_called()
        self.assertEqual(config_data, {"key1": "val1", "key2": "val2"}) # Original data unchanged

    @patch('builtins.open', new_callable=mock_open)
    @patch('json.dump')
    def test_save_config_auto_confirm_write_protected(self, mock_dump, mock_file):
        file_path = "/fake/path/config.json"
        config_data = {"key1": "old"}
        changes = {"key1": "new"}
        main.WRITE_PROTECTION = True # Enable write protection

        result = main.save_config_with_confirmation(file_path, config_data, changes, "Test Desc", auto_confirm=True)

        self.assertFalse(result)
        mock_file.assert_not_called() # Should not attempt to open file
        mock_dump.assert_not_called()
        self.assertEqual(config_data, {"key1": "new"}) # Data dict is still updated in memory

    @patch('builtins.input', return_value='y')
    @patch('builtins.open', new_callable=mock_open)
    @patch('json.dump')
    def test_save_config_prompt_yes(self, mock_dump, mock_file, mock_input):
        file_path = "/fake/path/config.json"
        config_data = {"key1": "old"}
        changes = {"key1": "new"}
        main.WRITE_PROTECTION = False

        result = main.save_config_with_confirmation(file_path, config_data, changes, "Test Desc", auto_confirm=False)

        self.assertTrue(result)
        mock_input.assert_called_once()
        mock_file.assert_called_once_with(file_path, "w")
        mock_dump.assert_called_once_with({"key1": "new"}, mock_file(), indent=4)

    @patch('builtins.input', return_value='n')
    @patch('builtins.open', new_callable=mock_open)
    @patch('json.dump')
    def test_save_config_prompt_no(self, mock_dump, mock_file, mock_input):
        file_path = "/fake/path/config.json"
        config_data = {"key1": "old"}
        changes = {"key1": "new"}
        main.WRITE_PROTECTION = False

        result = main.save_config_with_confirmation(file_path, config_data, changes, "Test Desc", auto_confirm=False)

        self.assertFalse(result)
        mock_input.assert_called_once()
        mock_file.assert_not_called()
        mock_dump.assert_not_called()
        self.assertEqual(config_data, {"key1": "old"}) # Data unchanged

    @patch('builtins.input', return_value='y')
    @patch('builtins.open', side_effect=IOError("Permission denied"))
    @patch('json.dump')
    def test_save_config_prompt_yes_write_error(self, mock_dump, mock_file, mock_input):
        file_path = "/fake/path/config.json"
        config_data = {"key1": "old"}
        changes = {"key1": "new"}
        main.WRITE_PROTECTION = False

        result = main.save_config_with_confirmation(file_path, config_data, changes, "Test Desc", auto_confirm=False)

        self.assertFalse(result) # Save failed
        mock_input.assert_called_once()
        mock_file.assert_called_once_with(file_path, "w") # Attempted to open
        mock_dump.assert_not_called() # Dump didn't happen due to error

    # ---- Test Path Functions ----
    @patch('platform.system', return_value='Windows')
    @patch('os.environ.get')
    @patch('os.path.exists')
    def test_get_user_config_base_path_windows(self, mock_exists, mock_getenv, mock_system):
        mock_getenv.return_value = 'C:\\Users\\TestUser'
        mock_exists.return_value = True
        expected = 'C:\\Users\\TestUser\\AppData\\Roaming\\BambuStudio\\user'
        self.assertEqual(main.get_user_config_base_path(), expected)
        mock_exists.assert_called_once_with(expected)

    @patch('platform.system', return_value='Linux')
    @patch('os.path.expanduser')
    @patch('os.path.exists')
    def test_get_user_config_base_path_linux(self, mock_exists, mock_expanduser, mock_system):
        mock_expanduser.return_value = '/home/testuser'
        mock_exists.return_value = True
        expected = '/home/testuser/.config/BambuStudio/user'
        self.assertEqual(main.get_user_config_base_path(), expected)
        mock_exists.assert_called_once_with(expected)

    @patch('platform.system', return_value='Darwin') # Mac uses same logic as Linux here
    @patch('os.path.expanduser')
    @patch('os.path.exists', return_value=False) # Test path not existing
    def test_get_user_config_base_path_not_found(self, mock_exists, mock_expanduser, mock_system):
         mock_expanduser.return_value = '/Users/testuser'
         self.assertIsNone(main.get_user_config_base_path())

    # Similar tests can be written for get_system_config_base_path

    @patch('os.listdir')
    @patch('os.path.isdir')
    def test_select_user_directory_single(self, mock_isdir, mock_listdir):
        mock_listdir.return_value = ['default', '12345']
        mock_isdir.side_effect = lambda p: os.path.basename(p) in ['default', '12345'] # Both are dirs
        base = "/fake/base/user"
        expected = os.path.join(base, '12345')
        self.assertEqual(main.select_user_directory(base), expected)

    @patch('os.listdir')
    @patch('os.path.isdir')
    def test_select_user_directory_none(self, mock_isdir, mock_listdir):
        mock_listdir.return_value = ['default'] # Only default
        mock_isdir.side_effect = lambda p: os.path.basename(p) == 'default'
        base = "/fake/base/user"
        self.assertIsNone(main.select_user_directory(base))

    @patch('builtins.input', return_value='2')
    @patch('os.listdir')
    @patch('os.path.isdir')
    def test_select_user_directory_multiple_select(self, mock_isdir, mock_listdir, mock_input):
        mock_listdir.return_value = ['default', 'user1', 'user2']
        mock_isdir.side_effect = lambda p: os.path.basename(p) in ['default', 'user1', 'user2']
        base = "/fake/base/user"
        expected = os.path.join(base, 'user2') # Selects 2nd non-default
        self.assertEqual(main.select_user_directory(base), expected)
        mock_input.assert_called_once()

    # ---- Test Main Functions (Integration Style with Mocking) ----

    @patch('main.select_config_file')
    @patch('main.load_config_file')
    @patch('main.get_inherited_value')
    @patch('main.calculate_base_speed_from_filament')
    @patch('main.calculate_derived_speeds')
    @patch('main.save_config_with_confirmation')
    @patch('main.get_file_from_arg') # For auto mode
    def test_calculate_and_apply_speeds_auto_mode(self, mock_get_file, mock_save, mock_calc_derived, mock_calc_base, mock_get_inherited, mock_load, mock_select):

        # --- Setup Mocks ---
        mock_args = MagicMock()
        mock_args.process_file = "my_process.json"
        mock_args.filament_file = "my_filament.json"
        mock_args.value = "750" # Optional travel speed override
        main.args = mock_args # Simulate parsed args being available globally

        process_file_path = os.path.join(self.process_path, "my_process.json")
        filament_file_path = os.path.join(self.filament_path, "my_filament.json")
        process_files = {"my_process": process_file_path}
        filament_files = {"my_filament": filament_file_path}

        mock_get_file.side_effect = [process_file_path, filament_file_path]

        process_data = {"name": "Test Process", "line_width": "0.45", "layer_height": "0.2"} # Initial data
        filament_data = {"name": "Test Filament", "filament_max_volumetric_speed": ["15"]}
        mock_load.side_effect = [process_data, filament_data] # Return data for process then filament

        # Mock get_inherited_value for travel_speed, line_width, layer_height
        # Note: The function returns list for some values, handle that
        mock_get_inherited.side_effect = [
            ["600"],  # Original travel_speed
            "0.45",   # line_width
            "0.2"     # layer_height
        ]

        base_speed_calc = 167 # Mock calculated base speed (15 / (0.45*0.2)) = 166.66 -> 167
        mock_calc_base.return_value = base_speed_calc

        # Mock derived speeds - include the original travel speed before override
        derived_speeds_calc = {
            "initial_layer": {"initial_layer": 33.4, "initial_infill": 58.45},
            "walls_perimeters": {"outer_wall": 111.89, "inner_wall": 167.0, "small_perimeters": 83.5, "vertical_shell": 133.6},
            "infill_surfaces": {"sparse_infill": 150.3, "internal_solid_infill": 138.61, "top_surface": 111.89},
            "bridges_supports": {"bridge": 28.39, "gap_infill": 138.61, "support_interface": 45.09},
            "travel": {"travel_speed": 600.0} # Original travel speed from get_inherited
        }
        mock_calc_derived.return_value = derived_speeds_calc

        mock_save.return_value = True # Simulate successful save

        # --- Execute ---
        main.calculate_and_apply_speeds(process_files, filament_files, auto_prompt_flag=False, auto_mode=True)

        # --- Assertions ---
        mock_get_file.assert_has_calls([
            call(mock_args.process_file, process_files, main.PROCESS_FILE_TYPE),
            call(mock_args.filament_file, filament_files, main.FILAMENT_FILE_TYPE)
        ])
        mock_load.assert_has_calls([call(process_file_path), call(filament_file_path)])
        mock_get_inherited.assert_has_calls([
            call(process_data, "travel_speed", process_files, process_file_path, self.process_path, self.system_process_path, main.PROCESS_FILE_TYPE),
            call(process_data, "line_width", process_files, process_file_path, self.process_path, self.system_process_path, main.PROCESS_FILE_TYPE),
            call(process_data, "layer_height", process_files, process_file_path, self.process_path, self.system_process_path, main.PROCESS_FILE_TYPE),
        ])
        mock_calc_base.assert_called_once_with(filament_data, Decimal("0.45"), Decimal("0.2"))
        mock_calc_derived.assert_called_once_with(base_speed_calc)

        # Check that save was called with the CORRECT derived speeds, including the override
        expected_changes = {
            'initial_layer': 33.4, 'initial_infill': 58.45,
            'outer_wall': 111.89, 'inner_wall': 167.0, 'small_perimeters': 83.5, 'vertical_shell': 133.6,
            'sparse_infill': 150.3, 'internal_solid_infill': 138.61, 'top_surface': 111.89,
            'bridge': 28.39, 'gap_infill': 138.61, 'support_interface': 45.09,
            'travel_speed': 750.0 # The overridden value from args.value
        }
        mock_save.assert_called_once_with(process_file_path, process_data, expected_changes, "process profile (speed settings)", auto_confirm=True)


    @patch('main.select_config_file')
    @patch('main.load_config_file')
    @patch('main.get_inherited_value')
    @patch('main.save_config_with_confirmation')
    @patch('builtins.input', side_effect=['215', 'k']) # Input: Best temp, Keep default initial
    def test_calibrate_nozzle_temperature_manual_mode(self, mock_input, mock_save, mock_get_inherited, mock_load, mock_select):
         # --- Setup ---
        filament_file_path = os.path.join(self.filament_path, "my_filament.json")
        filament_files = {"my_filament": filament_file_path}
        mock_select.return_value = filament_file_path

        filament_data = {"name": "PLA", "nozzle_temperature_initial_layer": 220} # Original data
        mock_load.return_value = filament_data
        mock_get_inherited.return_value = 220 # Mock return for inherited initial temp check

        # --- Execute ---
        main.calibrate_nozzle_temperature(filament_files, auto_prompt_flag=False, auto_mode=False)

        # --- Assertions ---
        mock_select.assert_called_once_with(filament_files, main.FILAMENT_FILE_TYPE)
        mock_load.assert_called_once_with(filament_file_path)
        mock_get_inherited.assert_called_once_with(filament_data, "nozzle_temperature_initial_layer", filament_files, filament_file_path, self.filament_path, self.system_filament_path, main.FILAMENT_FILE_TYPE)
        self.assertEqual(mock_input.call_count, 2) # Temp + Initial temp choice

        expected_changes = {
            "nozzle_temperature": 215.0,
            "nozzle_temperature_range_low": 185.0, # 215 - 30
            "nozzle_temperature_range_high": 225.0, # 215 + 10
            "nozzle_temperature_initial_layer": 220.0 # Kept original
        }
        mock_save.assert_called_once_with(filament_file_path, filament_data, expected_changes, "filament profile (nozzle temperatures)", auto_confirm=False)


    @patch('main.get_file_from_arg')
    @patch('main.load_config_file')
    @patch('main.save_config_with_confirmation')
    def test_calibrate_retraction_distance_auto_mode(self, mock_save, mock_load, mock_get_file):
        # --- Setup ---
        mock_args = MagicMock()
        mock_args.filament_file = "my_filament.json"
        mock_args.value = "0.8, 0.2, 3, 35" # start, step, rings, speed
        main.args = mock_args # Simulate parsed args

        filament_file_path = os.path.join(self.filament_path, "my_filament.json")
        filament_files = {"my_filament": filament_file_path}
        mock_get_file.return_value = filament_file_path

        filament_data = {"name": "PETG", "filament_retraction_length": 1.5, "filament_retraction_speed": 40}
        mock_load.return_value = filament_data

        value_list = main.parse_values(mock_args.value) # Need to parse values for the function

        # --- Execute ---
        main.calibrate_retraction_distance(filament_files, auto_prompt_flag=False, value_list=value_list, auto_mode=True)

        # --- Assertions ---
        mock_get_file.assert_called_once_with(mock_args.filament_file, filament_files, main.FILAMENT_FILE_TYPE)
        mock_load.assert_called_once_with(filament_file_path)

        # Calculation: 0.8 + (3 - 1) * 0.2 = 0.8 + 2 * 0.2 = 0.8 + 0.4 = 1.2
        expected_changes = {
            "filament_retraction_length": 1.2,
            "filament_retraction_speed": 35.0 # From value_list
        }
        mock_save.assert_called_once_with(filament_file_path, filament_data, expected_changes, "filament profile (retraction settings)", auto_confirm=True)


    @patch('builtins.input', side_effect=['1', '2', '3', 'q']) # Select options 1, 2, 3 then quit
    @patch('main.calculate_and_apply_speeds')
    @patch('main.calibrate_nozzle_temperature')
    @patch('main.calibrate_retraction_distance')
    def test_main_menu(self, mock_retract, mock_nozzle, mock_speed, mock_input):
        process_files = {"p": "/p"}
        filament_files = {"f": "/f"}
        base_path = "/base"
        main.main_menu(process_files, filament_files, base_path)

        self.assertEqual(mock_input.call_count, 4)
        mock_speed.assert_called_once_with(process_config_files=process_files, filament_config_files=filament_files)
        mock_nozzle.assert_called_once_with(filament_config_files=filament_files)
        mock_retract.assert_called_once_with(filament_config_files=filament_files)


if __name__ == '__main__':
    unittest.main(argv=['first-arg-is-ignored'], exit=False)