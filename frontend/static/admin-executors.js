(() => {
    document.querySelectorAll(".admin-executor-dialog").forEach((dialog) => {
        const form = dialog.querySelector("form");
        const name = dialog.querySelector("[data-dialog-name]");
        const cancel = dialog.querySelector("[data-dialog-cancel]");
        const position = form.elements.namedItem("position_id");
        const submit = form.querySelector('button[type="submit"]');
        let trigger = null;

        if (position) {
            position.addEventListener("change", () => {
                submit.disabled = !position.value || position.value === trigger.dataset.positionId;
            });
        }

        document.querySelectorAll(`[aria-controls="${dialog.id}"]`).forEach((button) => {
            button.addEventListener("click", () => {
                trigger = button;
                form.action = button.dataset.actionUrl;
                name.textContent = button.dataset.executorName;
                if (position) {
                    dialog.querySelector("[data-current-assignment]").textContent = button.dataset.assignment;
                    position.value = "";
                    submit.disabled = true;
                    for (const option of position.options) {
                        if (!option.value) continue;
                        option.hidden = option.disabled = option.value === button.dataset.positionId;
                    }
                } else {
                    form.elements.namedItem("user_id").value = button.dataset.userId;
                }
                dialog.showModal();
                document.documentElement.classList.add("admin-dialog-open");
                (position || cancel).focus();
            });
        });
        cancel.addEventListener("click", () => dialog.close());
        dialog.addEventListener("close", () => {
            document.documentElement.classList.remove("admin-dialog-open");
            if (trigger) trigger.focus();
        });
    });
})();
