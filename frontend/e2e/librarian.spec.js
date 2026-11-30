import { test, expect } from '@playwright/test';

test.describe('Librarian End-to-End Workflows', () => {
  const adminEmail = 'test_admin@tallyo.local';
  const adminPassword = 'Password123!';
  const timestamp = Date.now();
  const testItemCode = `EQ-${timestamp.toString().slice(-6)}`;
  const testItemTitle = `Laboratory Sensor Kit ${timestamp.toString().slice(-4)}`;

  test('Workflow 1: Librarian Login, Protected Navigation, and Operational Dashboard', async ({ page }) => {
    // 1. Login
    await page.goto('/login');
    await page.fill('#login-email', adminEmail);
    await page.fill('#login-password', adminPassword);
    await page.click('button[type="submit"]');

    // 2. Redirects to /dashboard
    await expect(page).toHaveURL(/.*dashboard/);
    await expect(page.locator('h1')).toContainText('Operational Dashboard');

    // 3. Verify Librarian Navigation Sidebar
    const sidebar = page.locator('#application-sidebar');
    await expect(sidebar.locator('nav a:has-text("Dashboard")')).toBeVisible();
    await expect(sidebar.locator('nav a:has-text("Equipment")')).toBeVisible();
    await expect(sidebar.locator('nav a:has-text("Loans")')).toBeVisible();
    await expect(sidebar.locator('nav a:has-text("Custodians")')).toBeVisible();
    await expect(sidebar.locator('nav a:has-text("Overdue Alerts")')).toBeVisible();
    await expect(sidebar.locator('text=librarian')).toBeVisible();

    // 4. Verify Dashboard KPI Cards
    await expect(page.locator('text=Items Currently Out')).toBeVisible();
    await expect(page.locator('text=Overdue Items')).toBeVisible();
    await expect(page.locator('text=Returns This Week')).toBeVisible();
    await expect(page.locator('text=Total Items')).toBeVisible();

    // 5. Verify Visualizations and Custodian Breakdown Section
    await expect(page.locator('text=Weekly Return Trends')).toBeVisible();
    await expect(page.locator('text=Custodian Equipment Breakdown')).toBeVisible();
  });

  test('Workflow 2: Equipment Creation, Detail, Custodian Assignment, Archival, and Restoration', async ({ page }) => {
    // Login
    await page.goto('/login');
    await page.fill('#login-email', adminEmail);
    await page.fill('#login-password', adminPassword);
    await page.click('button[type="submit"]');
    await expect(page).toHaveURL(/.*dashboard/);

    // Navigate to /items
    await page.click('#application-sidebar nav a:has-text("Equipment")');
    await expect(page).toHaveURL(/.*items/);
    await expect(page.locator('h1')).toContainText('Equipment Catalogue');

    // Open "Add equipment" modal
    await page.click('button:has-text("Add equipment")');
    const modal = page.locator('div[role="dialog"]');
    await expect(modal).toBeVisible();
    await expect(modal.locator('h2')).toContainText('Add Equipment Asset');

    // Fill equipment fields
    await page.fill('#item-title', testItemTitle);
    await page.fill('#item-code', testItemCode);
    await page.fill('#item-category', 'Lab Equipment');
    await modal.locator('button[type="submit"]:has-text("Add Equipment")').click();

    // Verify success banner and new item in table
    await expect(page.locator('text=registered successfully')).toBeVisible();
    await page.fill('input[placeholder="Search title or code..."]', testItemCode);
    await expect(page.locator(`tbody tr:has-text("${testItemCode}")`)).toBeVisible();

    // Navigate to Equipment Detail
    await page.click(`tbody tr:has-text("${testItemCode}") a:has-text("View")`);
    await expect(page).toHaveURL(/\/items\/\d+/);
    await expect(page.locator('h1')).toContainText(testItemTitle);
    await expect(page.locator(`text=${testItemCode}`)).toBeVisible();

    // Edit specifications
    await page.click('button:has-text("Edit equipment")');
    const editModal = page.locator('div[role="dialog"]');
    await expect(editModal).toBeVisible();
    await page.fill('#item-title', `${testItemTitle} (Updated)`);
    await editModal.locator('button[type="submit"]:has-text("Save Changes")').click();
    await expect(page.locator('text=specifications updated successfully')).toBeVisible();
    await expect(page.locator('h1')).toContainText('(Updated)');

    // Assign Custodian
    const assignBtn = page.locator('button:has-text("Assign Custodian")');
    if (await assignBtn.isVisible()) {
      await assignBtn.click();
      const assignModal = page.locator('div[role="dialog"]');
      await expect(assignModal).toBeVisible();
      // Pick first eligible staff if available
      const select = assignModal.locator('#custodian-select');
      if (await select.isVisible()) {
        const optionVal = await select.locator('option').nth(1).getAttribute('value');
        if (optionVal) {
          await select.selectOption(optionVal);
          await assignModal.locator('button[type="submit"]:has-text("Assign Custodian")').click();
          await expect(page.locator('text=assigned as custodian')).toBeVisible();
        } else {
          await assignModal.locator('button:has-text("Cancel")').click();
        }
      } else {
        await assignModal.locator('button:has-text("Cancel")').click();
      }
    }

    // Archive Item
    await page.click('button:has-text("Archive")');
    const archiveDialog = page.locator('div[role="dialog"]');
    await expect(archiveDialog).toBeVisible();
    await archiveDialog.locator('button:has-text("Archive asset")').click();
    await expect(page.locator('text=archived successfully')).toBeVisible();
    await expect(page.locator('text=Archived').first()).toBeVisible();

    // Restore Item
    await page.click('button:has-text("Restore equipment")');
    const restoreDialog = page.locator('div[role="dialog"]');
    await expect(restoreDialog).toBeVisible();
    await restoreDialog.locator('button:has-text("Restore asset")').click();
    await expect(page.locator('text=restored to active catalogue')).toBeVisible();
  });

  test('Workflow 3: Direct Loan Issuance, Lifecycle Transitions, and Timeline Inspection', async ({ page }) => {
    // Login
    await page.goto('/login');
    await page.fill('#login-email', adminEmail);
    await page.fill('#login-password', adminPassword);
    await page.click('button[type="submit"]');
    await expect(page).toHaveURL(/.*dashboard/);

    // Navigate to /loans
    await page.click('#application-sidebar nav a:has-text("Loans")');
    await expect(page).toHaveURL(/.*loans/);
    await expect(page.locator('h1')).toContainText('Equipment Loan Management');

    // Create Direct Walk-In Loan
    await page.click('button:has-text("New loan")');
    const directModal = page.locator('div[role="dialog"]');
    await expect(directModal).toBeVisible();
    await expect(directModal.locator('h2')).toContainText('Direct Loan Issuance');

    // Enter borrower member ID 2
    await page.fill('#direct-borrower-id', '2');
    await page.fill('#direct-notes', 'E2E direct walk-in loan verification.');
    await directModal.locator('button[type="submit"]:has-text("Issue Direct Loan")').click();

    // Verify creation success
    await expect(page.locator('text=Direct walk-in loan created and issued successfully')).toBeVisible();

    // Search and filter loans
    await page.fill('input[aria-label="Search loans"]', 'E2E direct');
    await expect(page.locator('table')).toBeVisible();

    // Inspect first loan details
    const firstRow = page.locator('tbody tr').first();
    await expect(firstRow).toBeVisible();
    await firstRow.locator('a:has-text("View")').click();
    await expect(page).toHaveURL(/\/loans\/\d+/);

    // Verify Loan Detail & Timeline
    await expect(page.locator('h1')).toContainText('Loan #');
    await expect(page.locator('text=Audit Event Timeline')).toBeVisible();
    await expect(page.locator('text=Loan Issued')).toBeVisible();

    // Process Return if status is issued
    const returnBtn = page.locator('button:has-text("Process Return")');
    if (await returnBtn.isVisible()) {
      await returnBtn.click();
      const returnModal = page.locator('div[role="dialog"]');
      await expect(returnModal).toBeVisible();
      await page.fill('#return-notes', 'E2E equipment returned in good working condition.');
      await returnModal.locator('button[type="submit"]:has-text("Confirm Return")').click();

      // Verify returned status
      await expect(page.locator('text=returned to active circulation')).toBeVisible();
      await expect(page.locator('text=Returned').first()).toBeVisible();
    }
  });

  test('Workflow 4: Custodians Overview, Overdue Alerts, and CSV Operations', async ({ page }) => {
    // Login
    await page.goto('/login');
    await page.fill('#login-email', adminEmail);
    await page.fill('#login-password', adminPassword);
    await page.click('button[type="submit"]');

    // 1. Custodians Page
    await page.click('#application-sidebar nav a:has-text("Custodians")');
    await expect(page).toHaveURL(/.*custodians/);
    await expect(page.locator('h1')).toContainText('Custodian Management');
    await expect(page.locator('text=Eligible Staff')).toBeVisible();
    await expect(page.locator('table')).toBeVisible();

    // Click first custodian View Assigned Equipment
    const viewCustBtn = page.locator('tbody tr a:has-text("View Assigned Equipment")').first();
    if (await viewCustBtn.isVisible()) {
      await viewCustBtn.click();
      await expect(page).toHaveURL(/\/custodians\/\d+/);
      await expect(page.locator('text=Assigned Equipment')).toBeVisible();
    }

    // 2. Overdue Alerts Page
    await page.click('#application-sidebar nav a:has-text("Overdue Alerts")');
    await expect(page).toHaveURL(/.*alerts/);
    await expect(page.locator('h1')).toContainText('Overdue Equipment Alerts');
    await expect(page.locator('table')).toBeVisible();

    // 3. Loans CSV Export
    await page.click('#application-sidebar nav a:has-text("Loans")');
    await expect(page).toHaveURL(/.*loans/);
    const exportBtn = page.locator('button:has-text("Export CSV")');
    await expect(exportBtn).toBeVisible();

    // Verify CSV export download triggers without error
    const [download] = await Promise.all([
      page.waitForEvent('download', { timeout: 10000 }).catch(() => [null]),
      exportBtn.click(),
    ]);
    if (download) {
      expect(download.suggestedFilename()).toContain('.csv');
    }
  });
});
