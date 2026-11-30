import { test, expect } from '@playwright/test';

test.describe('Member End-to-End Workflows', () => {
  const memberEmail = 'member_verifier@tallyo.dev';
  const memberPassword = 'MemberPass123!';

  test('Workflow 1: Member Registration, Login, Application Shell, and Logout', async ({ page }) => {
    const regTimestamp = Date.now();
    const regEmail = `e2e_reg_${regTimestamp}@tallyo.local`;
    const regPassword = 'Password123!';

    // 1. Navigate to registration
    await page.goto('/register');
    await expect(page.locator('h1')).toContainText('Create a Member account');

    // 2. Fill registration form
    await page.fill('#register-email', regEmail);
    await page.fill('#register-password', regPassword);
    await page.fill('#register-confirm-password', regPassword);
    await page.click('button[type="submit"]');

    // 3. Verify redirected to login with confirmation notice
    await expect(page).toHaveURL(/.*login/);
    await expect(page.locator('text=Account created successfully')).toBeVisible();

    // 4. Log in as newly registered Member
    await page.fill('#login-email', regEmail);
    await page.fill('#login-password', regPassword);
    await page.click('button[type="submit"]');

    // 5. Verify Member landing portal is /items (Equipment Catalogue)
    await expect(page).toHaveURL(/.*items/);
    await expect(page.locator('h1')).toContainText('Equipment Catalogue');

    // 6. Verify Member navigation sidebar items
    const sidebar = page.locator('#application-sidebar');
    await expect(sidebar.locator('nav a:has-text("Equipment")')).toBeVisible();
    await expect(sidebar.locator('nav a:has-text("My Loans")')).toBeVisible();
    await expect(sidebar.locator('text=Dashboard')).not.toBeVisible();
    await expect(sidebar.locator('text=Custodians')).not.toBeVisible();
    await expect(sidebar.locator('text=Overdue Alerts')).not.toBeVisible();

    // 7. Verify role badge in sidebar
    await expect(sidebar.locator('text=member')).toBeVisible();

    // 8. Log out using accessible sign-out control
    await page.click('button[aria-label="Sign out of Tallyo"]');
    await expect(page).toHaveURL(/.*login/);
  });

  test('Workflow 2: Catalogue Browsing, Loan Request, Personal Loans, and Timeline', async ({ page }) => {
    // Log in as Member
    await page.goto('/login');
    await page.fill('#login-email', memberEmail);
    await page.fill('#login-password', memberPassword);
    await page.click('button[type="submit"]');
    await expect(page).toHaveURL(/.*items/);

    // Verify Member cannot see Librarian-only management buttons
    await expect(page.locator('button:has-text("Add equipment")')).not.toBeVisible();
    await expect(page.locator('button:has-text("Import CSV")')).not.toBeVisible();
    await expect(page.locator('button:has-text("View Archived Assets")')).not.toBeVisible();

    // Filter by available items
    await page.selectOption('select[aria-label="Filter by availability status"]', 'available');

    // Find first available equipment item in catalogue
    const table = page.locator('table');
    await expect(table).toBeVisible();
    const availableRow = table.locator('tbody tr:has-text("Available")').first();
    await expect(availableRow).toBeVisible();

    // Click "View" to go to Equipment Detail
    await availableRow.locator('a:has-text("View")').click();
    await expect(page).toHaveURL(/\/items\/\d+/);

    // Verify item details and Member actions
    const requestBtn = page.locator('button:has-text("Request equipment")');
    if (await requestBtn.isVisible()) {
      await requestBtn.click();

      // Confirm dialog appears
      const dialog = page.locator('div[role="dialog"]');
      await expect(dialog).toBeVisible();
      await expect(dialog.locator('h2')).toContainText('Request Equipment Loan');
      await dialog.locator('button:has-text("Submit Request")').click();

      // Verify success notice
      await expect(page.locator('text=Loan requested successfully')).toBeVisible();
    }

    // Navigate to My Loans
    await page.click('#application-sidebar nav a:has-text("My Loans")');
    await expect(page).toHaveURL(/.*my-loans/);
    await expect(page.locator('h1')).toContainText('My Borrowed Equipment');

    // Verify table renders personal loans
    const myLoansTable = page.locator('table');
    await expect(myLoansTable).toBeVisible();

    // View loan detail if any loan row exists
    const firstLoanRow = myLoansTable.locator('tbody tr').first();
    if (await firstLoanRow.isVisible()) {
      await firstLoanRow.locator('a:has-text("View")').click();
      await expect(page).toHaveURL(/\/loans\/\d+/);

      // Verify Loan Detail view
      await expect(page.locator('h1')).toContainText('Loan #');
      await expect(page.locator('text=Audit Event Timeline')).toBeVisible();

      // Verify Member does not see librarian mutation actions
      await expect(page.locator('button:has-text("Issue Loan")')).not.toBeVisible();
      await expect(page.locator('button:has-text("Process Return")')).not.toBeVisible();
      await expect(page.locator('button:has-text("Mark Lost")')).not.toBeVisible();
    }
  });

  test('Workflow 3: Member Security Boundaries and RBAC Enforcement', async ({ page }) => {
    // Log in as Member
    await page.goto('/login');
    await page.fill('#login-email', memberEmail);
    await page.fill('#login-password', memberPassword);
    await page.click('button[type="submit"]');
    await expect(page).toHaveURL(/.*items/);

    // Attempt direct URL access to /dashboard (Librarian only)
    await page.goto('/dashboard');
    // ProtectedRoute redirects unauthorized roles to their default home (/items)
    await expect(page).toHaveURL(/.*items/);

    // Attempt direct URL access to /custodians (Librarian only)
    await page.goto('/custodians');
    await expect(page).toHaveURL(/.*items/);

    // Attempt direct URL access to /alerts (Librarian only)
    await page.goto('/alerts');
    await expect(page).toHaveURL(/.*items/);

    // Attempt direct URL access to /loans (Librarian loan management table)
    await page.goto('/loans');
    await expect(page).toHaveURL(/.*items/);
  });
});
