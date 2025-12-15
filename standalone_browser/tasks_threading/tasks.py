"""
Threading and task management for the browser.
"""

import threading


class Task:
    """A task to be executed on a thread."""
    
    def __init__(self, task_code, *args):
        self.task_code = task_code
        self.args = args

    def run(self):
        """Execute the task."""
        self.task_code(*self.args)
        self.task_code = None
        self.args = None


class SingleThreadedTaskRunner:
    """Task runner for single-threaded operation."""
    
    def __init__(self, tab):
        self.tab = tab
        self.needs_quit = False
        self.tasks = []

    def schedule_task(self, callback):
        """Schedule a task to run."""
        self.tasks.append(callback)
        self.tab.browser.needs_animation_frame = True

    def run_tasks(self):
        """Run all pending tasks."""
        while self.tasks:
            task = self.tasks.pop(0)
            task.run()

    def clear_pending_tasks(self):
        """Clear all pending tasks."""
        self.tasks = []

    def start_thread(self):
        """Start the thread (no-op for single-threaded)."""
        pass

    def set_needs_quit(self):
        """Signal that the runner should quit."""
        self.needs_quit = True

    def run(self):
        """Run the task runner (no-op for single-threaded)."""
        pass


class CommitData:
    """Data to commit from browser thread to main thread."""
    
    def __init__(self, url, scroll, height, display_list, composited_updates=None, accessibility_tree=None, focus=None):
        self.url = url
        self.scroll = scroll
        self.height = height
        self.display_list = display_list
        self.composited_updates = composited_updates or []
        self.accessibility_tree = accessibility_tree
        self.focus = focus


class TaskRunner:
    """Multi-threaded task runner."""
    
    def __init__(self, tab):
        self.condition = threading.Condition()
        self.tab = tab
        self.tasks = []
        self.main_thread = threading.Thread(
            target=self.run,
            name="Main thread",
        )
        self.needs_quit = False

    def schedule_task(self, task):
        """Schedule a task to run on the thread."""
        self.condition.acquire(blocking=True)
        self.tasks.append(task)
        self.condition.notify_all()
        self.condition.release()

    def set_needs_quit(self):
        """Signal that the thread should quit."""
        self.condition.acquire(blocking=True)
        self.needs_quit = True
        self.condition.notify_all()
        self.condition.release()

    def clear_pending_tasks(self):
        """Clear all pending tasks."""
        self.condition.acquire(blocking=True)
        self.tasks.clear()
        self.condition.release()

    def start_thread(self):
        """Start the worker thread."""
        self.main_thread.start()

    def run(self):
        """Main thread loop."""
        while True:
            self.condition.acquire(blocking=True)
            needs_quit = self.needs_quit
            self.condition.release()
            if needs_quit:
                self.handle_quit()
                return

            task = None
            self.condition.acquire(blocking=True)
            if len(self.tasks) > 0:
                task = self.tasks.pop(0)
            self.condition.release()
            if task:
                task.run()

            self.condition.acquire(blocking=True)
            if len(self.tasks) == 0 and not self.needs_quit:
                self.condition.wait()
            self.condition.release()

    def handle_quit(self):
        """Handle thread quit."""
        pass
