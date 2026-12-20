package repository

import (
	"context"
	"errors"
	"fmt"
	"time"

	"github.com/jackc/pgx/v5"
)

func lockAdminDormitory(ctx context.Context, tx pgx.Tx, userID int64) (*int64, error) {
	if _, err := tx.Exec(ctx, `SELECT pg_advisory_xact_lock($1)`, userID); err != nil {
		return nil, fmt.Errorf("заблокировать назначение администратора: %w", err)
	}
	var dormitoryID int64
	err := tx.QueryRow(ctx, `
		SELECT ap.dormitory_id
		FROM admin_profiles ap
		JOIN user_roles ur ON ur.user_id = ap.user_id
		JOIN roles r ON r.id = ur.role_id AND r.name = 'admin'
		WHERE ap.user_id = $1 AND ap.is_active
	`, userID).Scan(&dormitoryID)
	if errors.Is(err, pgx.ErrNoRows) {
		return nil, nil
	}
	if err != nil {
		return nil, fmt.Errorf("получить текущее назначение администратора: %w", err)
	}
	return &dormitoryID, nil
}

func recordAdminChange(ctx context.Context, tx pgx.Tx, managerID, adminID int64, previousID, newID *int64) error {
	_, err := tx.Exec(ctx, `
		INSERT INTO admin_assignment_history (admin_id, changed_by, previous_dormitory_id, new_dormitory_id)
		VALUES ($1, $2, $3, $4)
	`, adminID, managerID, previousID, newID)
	if err != nil {
		return fmt.Errorf("сохранить историю назначения администратора: %w", err)
	}
	return nil
}

type AdminHistoryEvent struct {
	AdminID                 int64     `json:"admin_id"`
	AdminName               string    `json:"admin_name"`
	AdminEmail              string    `json:"admin_email"`
	ChangedBy               int64     `json:"changed_by"`
	ManagerName             string    `json:"manager_name"`
	ManagerEmail            string    `json:"manager_email"`
	PreviousDormitoryNumber *int      `json:"previous_dormitory_number"`
	NewDormitoryNumber      *int      `json:"new_dormitory_number"`
	ChangedAt               time.Time `json:"changed_at"`
}

func (repo *Repository) AdminHistory(ctx context.Context, dormitoryID *int64) ([]AdminHistoryEvent, error) {
	rows, err := repo.db.Query(ctx, `
		SELECT h.admin_id,
		       CONCAT_WS(' ', a.last_name, a.first_name, a.middle_name) AS admin_name,
		       a.email AS admin_email, h.changed_by,
		       CONCAT_WS(' ', m.last_name, m.first_name, m.middle_name) AS manager_name,
		       m.email AS manager_email,
		       prev.number AS previous_dormitory_number,
		       dest.number AS new_dormitory_number, h.changed_at
		FROM admin_assignment_history h
		JOIN users a ON a.id = h.admin_id
		JOIN users m ON m.id = h.changed_by
		LEFT JOIN dormitories prev ON prev.id = h.previous_dormitory_id
		LEFT JOIN dormitories dest ON dest.id = h.new_dormitory_id
		WHERE $1::BIGINT IS NULL OR h.previous_dormitory_id = $1 OR h.new_dormitory_id = $1
		ORDER BY h.changed_at DESC, h.id DESC
	`, dormitoryID)
	if err != nil {
		return nil, fmt.Errorf("получить историю назначений: %w", err)
	}
	return pgx.CollectRows(rows, pgx.RowToStructByName[AdminHistoryEvent])
}
