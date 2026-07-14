import { promises as fs } from 'node:fs'

import { expect, test } from '@playwright/test'

const printerCategory = '打印机故障与维护'

test('admin can import, review, publish, and update the public dashboard', async ({
  page,
}, testInfo) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: '桌面运维工单看板' })).toBeVisible()
  await expect(page.getByLabel('选择周次')).toHaveValue('2026-W27')
  await expect(page.getByText(/共 32 单工单/)).toBeVisible()

  await page.goto('/admin/login')
  await page.getByLabel('用户名').fill('admin')
  await page.getByLabel('密码').fill('change-me')
  await page.getByRole('button', { name: '登录' }).click()

  await expect(page).toHaveURL(/\/admin\/imports$/)
  await expect(page.getByRole('heading', { name: '运维工单后台' })).toBeVisible()
  await expect(page.getByText('seed-2026-W27.xlsx')).toBeVisible()

  await page.getByRole('link', { name: '科室索引' }).click()
  await expect(page.getByRole('heading', { name: '科室索引' })).toBeVisible()
  await page.getByRole('button', { name: '新建科室' }).click()
  await page.getByLabel('规范科室名').fill('验收科')
  await page.getByRole('button', { name: '创建科室' }).click()
  await expect(page.getByText('已创建 验收科')).toBeVisible()
  await page.getByRole('link', { name: '导入' }).click()

  const csvPath = testInfo.outputPath('weeklyreport-w28.csv')
  await fs.writeFile(
    csvPath,
    '\ufeff日期,科室,问题描述,区域\n2026-07-06,验收科,测试打印机无法打印,护士站\n',
    'utf8',
  )

  const fileChooserPromise = page.waitForEvent('filechooser')
  await page.getByRole('button', { name: '选择文件上传' }).click()
  const fileChooser = await fileChooserPromise
  await fileChooser.setFiles(csvPath)

  await expect(page.getByText(/上传成功：weeklyreport-w28\.csv/)).toBeVisible()
  await expect(page.getByRole('progressbar', { name: '文件导入' })).toHaveAttribute(
    'aria-valuenow',
    '100',
  )
  await expect(page.getByText('导入完成', { exact: true })).toBeVisible()
  const batchRow = page.getByRole('row', { name: /weeklyreport-w28\.csv/ })
  await expect(batchRow).toBeVisible()
  await batchRow.getByRole('link', { name: '详情' }).click()

  await expect(page.getByText('weeklyreport-w28.csv')).toBeVisible()
  const firstRow = page.locator('tbody tr').first()
  await expect(firstRow.locator('select').first().locator('option:checked')).toHaveText('验收科')
  await firstRow.locator('select').nth(1).selectOption(printerCategory)
  await page.getByRole('button', { name: /保存修正/ }).click()
  await expect(page.getByText(/已保存 1 行修正/)).toBeVisible()

  await expect(page.getByRole('button', { name: '发布' })).toBeEnabled()
  await page.getByRole('button', { name: '发布' }).click()
  await expect(page.getByText(/发布成功：2026-W28 v1/)).toBeVisible()

  await page.getByRole('link', { name: '查看公开看板' }).click()
  await expect(page).toHaveURL(/\/$/)
  await page.getByLabel('选择周次').selectOption('2026-W28')
  await expect(page.getByLabel('选择周次')).toHaveValue('2026-W28')
  await expect(page.getByText(/共 1 单工单/)).toBeVisible()
  await expect(page.getByText(printerCategory)).toBeVisible()

  await page.goto('/admin/imports')
  const deleteCsvPath = testInfo.outputPath('weeklyreport-delete.csv')
  await fs.writeFile(
    deleteCsvPath,
    '\ufeff日期,科室,问题描述,区域\n2026-07-13,验收科,待删除的打印机测试,护士站\n',
    'utf8',
  )
  const deleteFileChooserPromise = page.waitForEvent('filechooser')
  await page.getByRole('button', { name: '选择文件上传' }).click()
  const deleteFileChooser = await deleteFileChooserPromise
  await deleteFileChooser.setFiles(deleteCsvPath)

  await expect(page.getByText(/上传成功：weeklyreport-delete\.csv/)).toBeVisible()
  const deleteRow = page.getByRole('row', { name: /weeklyreport-delete\.csv/ })
  await expect(deleteRow).toBeVisible()
  await deleteRow.getByRole('button', { name: '删除 weeklyreport-delete.csv' }).click()
  await deleteRow.getByRole('button', { name: '确认删除 weeklyreport-delete.csv' }).click()
  await expect(page.getByText('已删除草稿：weeklyreport-delete.csv')).toBeVisible()
  await expect(deleteRow).toHaveCount(0)
})
