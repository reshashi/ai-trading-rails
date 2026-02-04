'use client'

import { useState, useMemo } from 'react'
import { clsx } from 'clsx'

// ===== Types =====

export interface Column<T> {
  key: string
  header: string
  accessor: keyof T | ((row: T) => React.ReactNode)
  sortable?: boolean
  align?: 'left' | 'center' | 'right'
  width?: string
  className?: string
  headerClassName?: string
}

export interface DataTableProps<T> {
  data: T[]
  columns: Column<T>[]
  keyExtractor: (row: T) => string
  sortable?: boolean
  defaultSortKey?: string
  defaultSortDirection?: 'asc' | 'desc'
  onRowClick?: (row: T) => void
  emptyMessage?: string
  loading?: boolean
  className?: string
  headerClassName?: string
  rowClassName?: string | ((row: T, index: number) => string)
  stickyHeader?: boolean
}

// ===== Sort Icon Component =====

function SortIcon({ direction }: { direction: 'asc' | 'desc' | null }) {
  return (
    <span className="ml-1 inline-block">
      {direction === 'asc' && (
        <svg className="h-4 w-4" fill="currentColor" viewBox="0 0 20 20">
          <path
            fillRule="evenodd"
            d="M14.707 12.707a1 1 0 01-1.414 0L10 9.414l-3.293 3.293a1 1 0 01-1.414-1.414l4-4a1 1 0 011.414 0l4 4a1 1 0 010 1.414z"
            clipRule="evenodd"
          />
        </svg>
      )}
      {direction === 'desc' && (
        <svg className="h-4 w-4" fill="currentColor" viewBox="0 0 20 20">
          <path
            fillRule="evenodd"
            d="M5.293 7.293a1 1 0 011.414 0L10 10.586l3.293-3.293a1 1 0 111.414 1.414l-4 4a1 1 0 01-1.414 0l-4-4a1 1 0 010-1.414z"
            clipRule="evenodd"
          />
        </svg>
      )}
      {direction === null && (
        <svg className="h-4 w-4 opacity-30" fill="currentColor" viewBox="0 0 20 20">
          <path d="M7 7l3-3 3 3m0 6l-3 3-3-3" />
        </svg>
      )}
    </span>
  )
}

// ===== Loading Skeleton =====

function TableSkeleton<T>({ columns }: { columns: Column<T>[] }) {
  return (
    <>
      {[...Array(5)].map((_, i) => (
        <tr key={i} className="animate-pulse">
          {columns.map((col) => (
            <td key={col.key} className="px-6 py-4">
              <div className="h-4 rounded bg-gray-700" style={{ width: '60%' }} />
            </td>
          ))}
        </tr>
      ))}
    </>
  )
}

// ===== Main Component =====

export function DataTable<T>({
  data,
  columns,
  keyExtractor,
  sortable = true,
  defaultSortKey,
  defaultSortDirection = 'desc',
  onRowClick,
  emptyMessage = 'No data available',
  loading = false,
  className,
  headerClassName,
  rowClassName,
  stickyHeader = false,
}: DataTableProps<T>) {
  const [sortKey, setSortKey] = useState<string | null>(defaultSortKey || null)
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>(defaultSortDirection)

  // Handle column header click for sorting
  const handleSort = (key: string) => {
    if (sortKey === key) {
      setSortDirection((prev) => (prev === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortKey(key)
      setSortDirection('desc')
    }
  }

  // Sort data
  const sortedData = useMemo(() => {
    if (!sortKey || !sortable) return data

    const column = columns.find((c) => c.key === sortKey)
    if (!column) return data

    return [...data].sort((a, b) => {
      const aValue =
        typeof column.accessor === 'function'
          ? column.accessor(a)
          : a[column.accessor]
      const bValue =
        typeof column.accessor === 'function'
          ? column.accessor(b)
          : b[column.accessor]

      // Handle different types
      if (typeof aValue === 'number' && typeof bValue === 'number') {
        return sortDirection === 'asc' ? aValue - bValue : bValue - aValue
      }

      if (typeof aValue === 'string' && typeof bValue === 'string') {
        return sortDirection === 'asc'
          ? aValue.localeCompare(bValue)
          : bValue.localeCompare(aValue)
      }

      return 0
    })
  }, [data, sortKey, sortDirection, sortable, columns])

  // Get cell value
  const getCellValue = (row: T, column: Column<T>): React.ReactNode => {
    if (typeof column.accessor === 'function') {
      return column.accessor(row)
    }
    const value = row[column.accessor]
    return value as React.ReactNode
  }

  // Get row class name
  const getRowClassName = (row: T, index: number): string => {
    if (typeof rowClassName === 'function') {
      return rowClassName(row, index)
    }
    return rowClassName || ''
  }

  const alignClasses = {
    left: 'text-left',
    center: 'text-center',
    right: 'text-right',
  }

  return (
    <div className={clsx('overflow-hidden rounded-lg bg-gray-800', className)}>
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-gray-700">
          <thead
            className={clsx(
              'bg-gray-900',
              stickyHeader && 'sticky top-0 z-10',
              headerClassName
            )}
          >
            <tr>
              {columns.map((column) => {
                const isSortable = sortable && column.sortable !== false
                const isCurrentSort = sortKey === column.key

                return (
                  <th
                    key={column.key}
                    className={clsx(
                      'px-6 py-3 text-xs font-medium uppercase tracking-wider text-gray-400',
                      alignClasses[column.align || 'left'],
                      isSortable && 'cursor-pointer select-none hover:text-white',
                      column.headerClassName
                    )}
                    style={{ width: column.width }}
                    onClick={() => isSortable && handleSort(column.key)}
                  >
                    <span className="flex items-center">
                      {column.header}
                      {isSortable && (
                        <SortIcon
                          direction={isCurrentSort ? sortDirection : null}
                        />
                      )}
                    </span>
                  </th>
                )
              })}
            </tr>
          </thead>

          <tbody className="divide-y divide-gray-700">
            {loading ? (
              <TableSkeleton columns={columns} />
            ) : sortedData.length === 0 ? (
              <tr>
                <td
                  colSpan={columns.length}
                  className="px-6 py-12 text-center text-gray-400"
                >
                  {emptyMessage}
                </td>
              </tr>
            ) : (
              sortedData.map((row, index) => (
                <tr
                  key={keyExtractor(row)}
                  className={clsx(
                    'transition-colors',
                    onRowClick && 'cursor-pointer hover:bg-gray-750',
                    getRowClassName(row, index)
                  )}
                  onClick={() => onRowClick?.(row)}
                >
                  {columns.map((column) => (
                    <td
                      key={column.key}
                      className={clsx(
                        'whitespace-nowrap px-6 py-4 text-sm',
                        alignClasses[column.align || 'left'],
                        column.className
                      )}
                    >
                      {getCellValue(row, column)}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

// ===== Simple Table Variant =====

interface SimpleTableProps {
  headers: string[]
  rows: React.ReactNode[][]
  className?: string
}

export function SimpleTable({ headers, rows, className }: SimpleTableProps) {
  return (
    <div className={clsx('overflow-hidden rounded-lg bg-gray-800', className)}>
      <table className="min-w-full divide-y divide-gray-700">
        <thead className="bg-gray-900">
          <tr>
            {headers.map((header, i) => (
              <th
                key={i}
                className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-400"
              >
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-700">
          {rows.map((row, i) => (
            <tr key={i}>
              {row.map((cell, j) => (
                <td key={j} className="whitespace-nowrap px-6 py-4 text-sm">
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
