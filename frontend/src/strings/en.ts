// All UI text lives here so another language can be added later.
export const t = {
  appName: 'ShopPilot',
  skipToContent: 'Skip to content',
  nav: { orders: 'Orders', inventory: 'Inventory', customers: 'Customers', reports: 'Reports' },
  pending: (week: string) => `This screen is not built yet. It is planned for ${week}.`,
  notFound: 'Page not found',
  backToOrders: 'Go to Orders',
  login: 'Sign in',
} as const;
