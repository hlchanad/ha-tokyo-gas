import playwright, { Browser, Page } from 'playwright';
import { URL_DASHBOARD, URL_ELECTRICITY_USAGE, URL_LOGIN, URL_TOP_PAGE } from './constant';
import { Logger, Usage } from './types';

type BrowserLauncher = () => Promise<Browser>;

export async function withBrowser<T>(
  logger: Logger,
  operation: (page: Page) => Promise<T>,
  launchBrowser: BrowserLauncher = () => playwright.chromium.launch({
    executablePath: '/usr/bin/chromium-browser',
    // headless: false,
  }),
): Promise<T> {
  const browser = await launchBrowser();
  try {
    const context = await browser.newContext();
    const page = await context.newPage();
    return await operation(page);
  } finally {
    try {
      await browser.close();
      logger.info('Closed browser');
    } catch (error) {
      logger.error({ err: { name: error instanceof Error ? error.name : 'Error' } }, 'Browser close failed');
    }
  }
}

export async function triggerAndWaitForResponse<T>(
  responsePromise: Promise<T>,
  trigger: () => Promise<unknown>,
): Promise<T> {
  const [response] = await Promise.all([responsePromise, trigger()]);
  return response;
}

export async function TokyoGasScraper(
  username: string,
  password: string,
  logger: Logger,
) {
  async function spyOnGraphqlResponse(page: Page, key: string) {
    return page.waitForResponse(async response => {
      if (!/graphql$/.test(response.url())) {
        return false;
      }
      const body = await response.json();
      return 'data' in body && key in body.data;
    });
  }

  async function login(page: Page) {
    await page.goto(URL_TOP_PAGE);
    await page.getByRole('link', { name: 'ログイン', exact: false }).first().click();
    logger.info('Clicked login button');
    await page.waitForURL(URL_LOGIN);
    await page.fill('input#loginId', username);
    await page.fill('input#password', password);
    await page.click('#submit-btn');
    logger.info('Submitted credentials');
  }

  async function navigateToHourlyElectricityUsage(page: Page) {
    await page.goto(URL_ELECTRICITY_USAGE);
    logger.info('Navigated to Electricity Usage Page');
  }

  const isHourlyElectricityUsage = (value: unknown): value is {
    operationName: 'HourlyElectricityUsage';
    variables: { targetDate: string | null };
  } => {
    if (!value || typeof value !== 'object') {
      return false;
    }
    const request = value as { operationName?: unknown; variables?: unknown };
    return request.operationName === 'HourlyElectricityUsage'
      && !!request.variables
      && typeof request.variables === 'object'
      && 'targetDate' in request.variables;
  };

  async function fetchElectricityUsageRange(dates: string[]): Promise<Usage[]> {
    if (dates.length === 0) {
      return [];
    }
    return withBrowser(logger, async page => {
      await login(page);
      await page.waitForURL(URL_DASHBOARD);
      logger.info('Logged in to TokyoGas');

      let currentTargetDate = dates[0];
      await page.route(/graphql$/, async route => {
        const rawPostData = route.request().postData();
        if (!rawPostData) {
          await route.continue();
          return;
        }
        let postData: unknown;
        try {
          postData = JSON.parse(rawPostData);
        } catch {
          await route.continue();
          return;
        }
        if (!isHourlyElectricityUsage(postData)) {
          await route.continue();
          return;
        }

        postData.variables.targetDate = currentTargetDate;
        await route.continue({ postData: JSON.stringify(postData) });
      });

      const allRows: Usage[] = [];
      for (const date of dates) {
        currentTargetDate = date;
        await navigateToHourlyElectricityUsage(page);
        const responsePromise = spyOnGraphqlResponse(page, 'hourlyElectricityUsage');
        logger.info('Set interceptor for request and response');
        const response = await triggerAndWaitForResponse(
          responsePromise,
          () => page.getByRole('button', { name: '時間' }).click(),
        );
        const body = await response.json() as { data: { hourlyElectricityUsage: Usage[] } };
        allRows.push(...body.data.hourlyElectricityUsage);
      }

      allRows.sort((a, b) => new Date(a.date).getTime() - new Date(b.date).getTime());
      return allRows;
    });
  }

  return {
    async verifyCredentials() {
      return withBrowser(logger, async page => {
        await login(page);
        return Promise.race([
          page.waitForURL(URL_DASHBOARD).then(() => true),
          page.waitForSelector('text="「ログインID」もしくは「パスワード」が正しくありません。"')
            .then(() => false),
        ]);
      });
    },
    fetchElectricityUsage(date: string) {
      return fetchElectricityUsageRange([date]);
    },
    fetchElectricityUsageRange,
  };
}
