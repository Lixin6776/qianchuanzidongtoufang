from app.execution.cdp.plan_split_reader import find_existing_plan_list_page


class Page:
    def __init__(self, url):
        self.url = url


def test_plan_split_reader_only_reuses_existing_qianchuan_list_pages():
    detail = Page("https://qianchuan.jinritemai.com/overall-prom/detail?aavid=1")
    business = Page("https://business.oceanengine.com/ebp/account-manage")
    listing = Page("https://qianchuan.jinritemai.com/overall-prom?aavid=1&campaignType=1")

    assert find_existing_plan_list_page([detail, business]) is None
    assert find_existing_plan_list_page([detail, business, listing]) is listing
