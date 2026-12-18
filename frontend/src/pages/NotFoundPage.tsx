import { Link } from "react-router-dom";

export default function NotFoundPage() {
  return (
    <div className="empty-state">
      <p className="empty-title">页面不存在</p>
      <p className="empty-hint">链接可能已失效，或该功能尚未在本次交付中开放</p>
      <div className="empty-action">
        <Link className="btn btn-primary" to="/">
          返回平台概览
        </Link>
      </div>
    </div>
  );
}
