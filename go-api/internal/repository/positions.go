package repository

import (
	"context"
	"errors"
	"fmt"

	"github.com/jackc/pgx/v5"
)

var ErrPositionNotFound = errors.New("position not found")

type Position struct {
	ID   int64  `json:"id"`
	Name string `json:"name"`
}

func (repo *Repository) GetPositions(ctx context.Context) ([]Position, error) {
	query := `SELECT id, name FROM positions ORDER BY id`

	rows, err := repo.db.Query(ctx, query)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	positions := make([]Position, 0)

	for rows.Next() {
		var position Position

		err := rows.Scan(&position.ID, &position.Name)
		if err != nil {
			return nil, err
		}

		positions = append(positions, position)
	}

	if err := rows.Err(); err != nil {
		return nil, err
	}

	return positions, nil
}

func (repo *Repository) GetPositionName(ctx context.Context, positionID int64) (string, error) {
	var name string
	if err := repo.db.QueryRow(ctx, `
		SELECT name
		FROM positions
		WHERE id = $1
	`, positionID).Scan(&name); err != nil {
		if errors.Is(err, pgx.ErrNoRows) {
			return "", ErrPositionNotFound
		}
		return "", fmt.Errorf("получить специальность по ID: %w", err)
	}

	return name, nil
}
