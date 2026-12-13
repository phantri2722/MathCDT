import Link from "next/link";

export default function NotFound() {
  return <main id="main-content" className="flex min-h-svh flex-col items-center justify-center gap-5 p-8 text-center"><span className="text-sm text-primary">MathCDT · 404</span><h1 className="text-3xl">Không tìm thấy trang</h1><Link href="/" className="ui-button" data-variant="primary" data-size="md">Về trang chủ</Link></main>;
}
