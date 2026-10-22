/**
 * Smart Daily Task Management System (SmartDay)
 * Client-Side JavaScript
 */

document.addEventListener('DOMContentLoaded', function () {
    // 1. Auto-dismiss flash alerts after 4.5 seconds
    const alerts = document.querySelectorAll('.alert-dismissible');
    alerts.forEach(function (alert) {
        setTimeout(function () {
            const bsAlert = new bootstrap.Alert(alert);
            bsAlert.close();
        }, 4500);
    });

    // 2. Populate Edit Task Modal dynamically
    const editModal = document.getElementById('editTaskModal');
    if (editModal) {
        editModal.addEventListener('show.bs.modal', function (event) {
            const button = event.relatedTarget;
            if (!button) return;

            const taskId = button.getAttribute('data-id');
            const title = button.getAttribute('data-title');
            const description = button.getAttribute('data-description');
            const priority = button.getAttribute('data-priority');
            const dueDate = button.getAttribute('data-due-date');
            const estHours = button.getAttribute('data-estimated-hours');
            const status = button.getAttribute('data-status');
            const categoryId = button.getAttribute('data-category-id');

            // Update form action
            const editForm = document.getElementById('editTaskForm');
            editForm.action = `/tasks/edit/${taskId}`;

            // Populate form fields
            document.getElementById('edit_title').value = title || '';
            document.getElementById('edit_description').value = description || '';
            document.getElementById('edit_priority').value = priority || 'Medium';
            document.getElementById('edit_due_date').value = dueDate || '';
            document.getElementById('edit_estimated_hours').value = estHours || '1.0';
            document.getElementById('edit_status').value = status || 'Pending';
            
            const categorySelect = document.getElementById('edit_category_id');
            if (categorySelect) {
                categorySelect.value = categoryId || '';
            }
        });
    }

    // 3. Confirm Delete Prompts
    const deleteForms = document.querySelectorAll('.form-delete-confirm');
    deleteForms.forEach(function (form) {
        form.addEventListener('submit', function (e) {
            if (!confirm('Are you sure you want to permanently delete this task?')) {
                e.preventDefault();
            }
        });
    });
});
