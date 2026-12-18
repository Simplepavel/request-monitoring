(() => {
    const dialog = document.getElementById("executor-deactivate-dialog");
    if (!dialog) return;
    const form = document.getElementById("executor-deactivate-form");
    const userId = document.getElementById("deactivate-user-id");
    const name = document.getElementById("deactivate-executor-name");
    const cancel = document.getElementById("cancel-deactivate");
    let trigger = null;

    document.querySelectorAll("[data-executor-deactivate]").forEach((button) => {
        button.addEventListener("click", () => {
            trigger = button;
            form.action = button.dataset.actionUrl;
            userId.value = button.dataset.userId;
            name.textContent = button.dataset.executorName;
            dialog.showModal();
            document.documentElement.classList.add("admin-dialog-open");
            cancel.focus();
        });
    });
    cancel.addEventListener("click", () => dialog.close());
    dialog.addEventListener("close", () => {
        document.documentElement.classList.remove("admin-dialog-open");
        if (trigger) trigger.focus();
    });
})();
