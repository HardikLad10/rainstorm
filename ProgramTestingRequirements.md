# Program Testing Requirements

The following are the testing requirements for this program.

1.  The demo will use two datasets, described as follows. At the time of the demo, these datasets will be available on all Virtual Machines (VMs).
    *   The test datasets are `dataset1.csv` and `dataset2.csv` in the `dataset` folder.
    *   The datasets are in CSV format.
    *   Please ensure the datasets are available locally on all VMs.

2.  Rainstorm will be invoked as follows:
    `RainStorm <Nstages> <Ntasks_per_stage> <op1_exe> <op1_args> ... <opNstages_exe> <opNstages_args> <hydfs_src_directory> <hydfs_dest_filename> <exactly_once> <autoscale_enabled> <INPUT_RATE> <LW> <HW>`
    1.  **For all tests, we will use Ntasks_per_stage = 3.**
    2.  `hydfs_src_directory` will be the dataset filename on HyDFS. Please ensure it is loaded into HyDFS. **Alternatively, you can place the file on the local file system of all VMs and let the Source read from the local file system.**

3.  Implement the following commands for the demo:
    1.  `list_tasks`: Query the Leader process for task details. For each task process, output its VM, PID, op_exe, and local log file.
    2.  `kill_task`: Given a task's VM and PID, abruptly terminate that task process. Send `kill -9` or a similar signal - **not a graceful shutdown**.

4.  We require you to implement some logging features for the demo. **Logs should be written to local files, and all log entries should be timestamped.**
    1.  **Each invocation of RainStorm or a RainStorm task should use a new log file. Do not discard or overwrite local log files between tests.**
    2.  At the Leader process, record the following events (per MP4 specifications):
        1.  Start and end of the entire run.
        2.  Start and end of each task.
        3.  Restarts after task failure.
        4.  Any task start or stop triggered by autoscaling.
        5.  *Additionally*,
            1.  When recording task start/restart events, include the task's VM, PID, op_exe, and local log filename in the Leader's log entry.
            2.  Record the processing rate of each task (tuples/sec) every second.
            3.  When an autoscaling event occurs, record whether it is an upscaling or downscaling event and the measured tuples/sec.
    3.  At Task processes, record the following events (per MP4 specifications):
        1.  Start and restart of the task.
        2.  Additionally, record:
            1.  Every tuple output by the task.
            2.  For "exactly-once" semantics, clearly record any rejected duplicate tuples (so that we can grep for them in the local log file).

5.  While testing the system, you should create your own test cases and applications to verify the behavior of the RainStorm implementation. Your tests should cover autoscaling, exactly-once semantics, and any other important aspects of RainStorm. These tests are for your benefit; we will not ask to see them.

6.  To help you get started, here is a pre-test **(not used for the demo, nor graded)**:
    1.  **Application 0: Pre-test Application**
        1.  Stage 1 (Filter or Transform): Identity operator; when an input tuple is received, output it unmodified.
    2.  **Test 0 (RainStorm Basic Functionality) [0%]:**
        1.  Run Application 0 on Dataset 1:
            1.  Exactly-once enabled.
            2.  INPUT_RATE = 100 tuples/sec.
        2.  While running, verify that RainStorm is able to drain tuples at the input rate.
        3.  Verify that your RainStorm output contains the same data as the original dataset (the order of lines may differ).
        4.  Note: Application 0 has only one operator that does no processing work, so your RainStorm implementation must at least be able to handle this input rate. **Ensure your implementation meets this benchmark so you can finish the demo on time!**

7.  Before the demo, write the following RainStorm applications as specified: **Note: Some parameters will be provided to you at the time of the demo. You can provide these parameters to your operators via `opX_args`.**
    1.  **Application 1: Filter & Count**
        1.  **Stage 1 (Filter):** Accept all lines containing *pattern A*. (*pattern A* will be provided during the demo.) You need to perform case-sensitive string matching.
        2.  **Stage 2 (AggregateByKey):** Group by the *N*-th column in the dataset and calculate the number of lines in each group.
            1.  *N* will be provided during the demo.
            2.  *You should treat missing data as an empty string—i.e., a key of its own. Treat a single space (' ') as a separate key.*
            3.  ***Note that the system should correctly partition the output from Stage 1 to Stage 2 so that Stage 2 can correctly calculate the count for each key.***
    2.  **Application 2: Filter & Transform**
        1.  **Stage 1 (Filter):** Accept all lines containing *pattern B*. (*pattern B* will be provided during the demo.) You need to perform case-sensitive string matching.
        2.  **Stage 2 (Transform):** Output fields 1-3 of the line (i.e., the first three fields), separated by commas.

8.  In addition, please **script the tests** described below in advance. Specifically, create a script for each test case to call Rainstorm with the correct parameters. Keep parameters like patterns configurable/editable in the script. This will help you complete the demo faster. **So, please do not skip this step.**

9.  During the demo, we will ask you to perform the following tests. We recommend that you execute these tests via scripts to help finish on time:
    1.  **Test 1 (RainStorm Correctness and Performance without Failures) [20%]:**
        1.  Run Application 1 on Dataset 1.
            1.  **Exactly-once enabled**
            2.  **INPUT_RATE = 100 tuples/sec**
        2.  **Check 1:** Output should be written continuously to the output file on HyDFS. We will check for continuous output by:
            1.  Monitoring the task's local log file.
            2.  Viewing the content of the output file on HyDFS.
        3.  **Check 2 - Correctness:** The TA will ask you to show the output file on HyDFS, the line count statistics, and grep for occurrences of one/multiple keywords in the result.
        4.  **Check 3 - Performance:** The time to process the entire dataset should be within 30 ± error seconds.
    2.  **Test 2 (Exactly-once Semantics under Failure) [10%]:**
        1.  Run Application 1 on Dataset 1.
            1.  **Exactly-once enabled**
            2.  **INPUT_RATE = 100 tuples/sec**
        2.  Approximately 10 seconds later, terminate a RainStorm task process while the application is streaming output. The TA will pick that task. Source tasks and stateful tasks will not be terminated.
        3.  **Do not run at a speed exceeding 100 tuples/sec; otherwise, performing this test will be extremely challenging.**
        4.  RainStorm should restart the failed task, and that task should resume its work in that stage.
        5.  The TA will check:
            1.  The results of the failure-free run and the run with failure should be identical. We will use `diff`.
            2.  There are no duplicates in the output. We will use `sort|uniq -c` to verify this.
    3.  **Test 3 (Autoscaling without Failures) [15%]:**
        1.  Run Application 2 on Dataset 2.
        2.  1. Autoscaling enabled.
            2. The TA will provide INPUT_RATE, LW (Low Watermark), and HW (High Watermark) during the demo.
        3.  Autoscaling decisions should be made within **at most 5 seconds** after the tuple rate threshold is breached.
        4.  Changes in pattern frequency will cause the data rate to be higher than your HW or lower than your LW.
        5.  **The TA will check the adjustment of the number of tasks in Stage 2.**
    4.  **Test 4 (Log Files on HyDFS) [10%]:**
        1.  For one task in Application 1, show the contents of the log file on HyDFS related to exactly-once semantics (not the task's local log).
        2.  Some questions we might ask:
        3.  1. *How does the system track records processed so far?*
            2. *How is the underlying HyDFS used to discard duplicates?*
    5.  **Test 5 (Quick Code Walkthrough) [5%]:**
        1.  We will check that you have not hardcoded the transformation logic but have actually implemented MP4 as a general-purpose system.
        2.  If we find that you have hardcoded the system, or the generated code cannot be explained, you may lose more points than the 5 points allocated for Test 5.