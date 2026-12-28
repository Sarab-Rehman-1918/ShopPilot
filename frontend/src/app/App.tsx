import { Link, Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from './AppShell';
import { LoginPage } from '../features/auth/LoginPage';
import { RequireAuth } from '../features/auth/RequireAuth';
import { ExhibitionPage } from '../features/exhibition/ExhibitionPage';
import { CustomerCreatePage } from '../features/customers/CustomerCreatePage';
import { CustomerDetailPage } from '../features/customers/CustomerDetailPage';
import { CustomerImportPage } from '../features/customers/CustomerImportPage';
import { CustomersPage } from '../features/customers/CustomersPage';
import { InventoryPage } from '../features/inventory/InventoryPage';
import { ProductFormPage } from '../features/inventory/ProductFormPage';
import { ProductImportPage } from '../features/inventory/ProductImportPage';
import { OrdersPage } from '../features/orders/OrdersPage';
import { ReportsPage } from '../features/reports/ReportsPage';
import { t } from '../strings/en';

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/exhibition" element={<ExhibitionPage />} />
      <Route element={<RequireAuth />}>
        <Route element={<AppShell />}>
          <Route index element={<Navigate to="/orders" replace />} />
          <Route path="/orders" element={<OrdersPage />} />
          <Route path="/inventory" element={<InventoryPage />} />
          <Route path="/inventory/new" element={<ProductFormPage />} />
          <Route path="/inventory/import" element={<ProductImportPage />} />
          <Route path="/inventory/:id/edit" element={<ProductFormPage />} />
          <Route path="/customers" element={<CustomersPage />} />
          <Route path="/customers/new" element={<CustomerCreatePage />} />
          <Route path="/customers/import" element={<CustomerImportPage />} />
          <Route path="/customers/:id" element={<CustomerDetailPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="*" element={<section><h1>{t.notFound}</h1><Link to="/orders">{t.backToOrders}</Link></section>} />
        </Route>
      </Route>
    </Routes>
  );
}
