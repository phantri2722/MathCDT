# Component dùng chung của MathCDT

- Next.js App Router, TypeScript, Tailwind CSS v4 and Lucide React.
- Shared primitives are exported from `@/shared/ui/primitives`.
- `LinkButton` áp dụng cùng biến thể/size/tone cho Next.js Link, dùng cho chuyển trang.
- `Modal` từ `@/shared/ui/dialog` nhận `open`, `onClose`, `title`, `children`, `actions`; hỗ trợ Escape, giữ focus và trả focus về nút mở.
- `Button`: native button props plus `variant?: 'primary' | 'secondary' | 'outline' | 'text'`, `size?: 'sm' | 'md'`, `state?: 'default' | 'hover' | 'pressed' | 'focused'`, `iconOnly?: boolean`, `tone?: 'primary' | 'danger' | 'success' | 'warning' | 'info'`.
- `Tag`: `tone?: 'neutral' | 'primary' | 'danger' | 'success' | 'warning' | 'info'`, `withIcon?: boolean`, `children?: ReactNode`.
- `Checkbox`: native input props except type plus `label?: string`, `indeterminate?: boolean`, `state?: 'default' | 'hover' | 'pressed' | 'focused'`.
- `Radio`: native input props except type plus `label?: string`, `state?: 'default' | 'hover' | 'pressed' | 'focused'`.
- `Toggle`: `checked?: boolean`, `defaultChecked?: boolean`, `onCheckedChange?: (checked: boolean) => void`, `label?: string`, `disabled?: boolean`, `state?: 'default' | 'hover' | 'pressed' | 'focused'`.
- Typography uses local Be Vietnam Pro with complete Latin/Vietnamese TTF faces at weights 400, 500, 600 and 700, including equations; main foreground #0A0A0A, body #424242, primary #5E47D2, hover #694DF9, pressed #220F80, background #F7F5FF, focus #E2DCFF, border #BCB0F5. Shared CSS token names: `--primary`, `--primary-hover`, `--primary-pressed`, `--primary-bg`, `--primary-focus`, `--primary-border`, `--danger`, `--success`, `--warning`, `--info`.
- Palette đầy đủ được giữ trong `@/shared/theme/colors`.
- Các màn hình chức năng nằm trong `src/features/` và được gắn route tại `src/app/`.
